#include "die_budget.h"

#include <algorithm>
#include <cstdlib>
#include <string>
#include <array>
#include <deque>
#include <limits>
#include <unordered_map>

#include "globals.h"
#include "pack_types.h"
#include "pb_type_layers.h"
#include "prepack.h"
#include "cluster_placement.h"
#include "timing_info.h"
#include "vtr_log.h"
#include "vpr_utils.h"

namespace {

struct DieBudget {
    bool on = false;
    float xing = 137e-12;      // delay of one die crossing [s]
    float margin = 1.0;        // budget must be >= margin * xing to allow a crossing
    float xing_model = 137e-12; // the crossing in the packer's own delay units (see die_budget_init)
    float soft_weight = 1.0;   // per crossing, times criticality
    float hard_weight = 100.0; // per crossing the budget does not allow
    float fill_weight = 0.0;   // per choice of the emptier half while the other half is fuller (fill halves one at a time)
    size_t max_fanout = 64;    // skip larger nets (resets, enables): they are not timing paths
    vtr::vector<AtomPinId, float> crit;   // sink pin -> setup criticality
    vtr::vector<AtomPinId, char> tight;   // sink pin -> 1 if its budget does not allow a crossing
    std::unordered_map<const t_pb_type*, bool> multi_die; // root pb_type -> spans >1 layer
    long long n_calls = 0, n_penalised = 0, n_refused = 0;
    bool strict = false;
    std::unordered_map<const void*, std::array<int, 2>> used; // cluster -> primitives used per die
};

DieBudget g_db;

const t_pb_graph_node* root_of(const t_pb_graph_node* node) {
    while (!node->is_root()) node = node->parent_pb_graph_node;
    return node;
}

bool spans_dies(const t_pb_graph_node* primitive) {
    const t_pb_type* root = root_of(primitive)->pb_type;
    auto it = g_db.multi_die.find(root);
    if (it != g_db.multi_die.end()) return it->second;
    bool multi = pb_type_max_layer_offset(*root) > 0;
    g_db.multi_die[root] = multi;
    return multi;
}

// -1 when the atom is not packed yet or not in a cluster that spans dies.
int atom_die(AtomBlockId blk) {
    const t_pb_graph_node* node = g_vpr_ctx.atom().lookup.atom_pb_graph_node(blk);
    if (!node || !spans_dies(node)) return -1;
    return pb_graph_node_layer_offset(*node);
}

const t_pb* root_pb(AtomBlockId blk) {
    const t_pb* pb = g_vpr_ctx.atom().lookup.atom_pb(blk);
    while (pb && pb->parent_pb) pb = pb->parent_pb;
    return pb;
}

bool is_comb(const AtomNetlist& nl, AtomBlockId blk) {
    return nl.block_type(blk) == AtomBlockType::BLOCK && nl.block_clock_pins(blk).empty();
}

bool skip_net(const AtomNetlist& nl, AtomNetId net) {
    return !net || nl.net_is_ignored(net) || nl.net_is_global(net) || nl.net_sinks(net).size() > g_db.max_fanout;
}

} // namespace

bool die_budget_enabled() { return g_db.on; }

int die_budget_tight(AtomPinId sink) {
    if (!g_db.on || size_t(sink) >= g_db.tight.size()) return -1;
    return g_db.tight[sink];
}

void die_budget_init(const t_packer_opts& opts, const SetupTimingInfo& timing_info, const Prepacker& prepacker) {
    g_db = DieBudget();
    g_db.on = opts.pack_die_budget;
    if (!g_db.on) return;
    g_db.xing = opts.pack_die_xing_delay;
    g_db.margin = opts.pack_die_budget_margin;
    g_db.soft_weight = opts.pack_die_soft_weight;
    g_db.hard_weight = opts.pack_die_hard_weight;
    g_db.fill_weight = opts.pack_die_fill_weight;
    g_db.strict = opts.pack_die_hard_weight < 0;   // negative hard weight = strict (refuse)
    if (g_db.strict) g_db.hard_weight = 100.0;
    // The packer's timing model charges every routed connection the same inter-cluster delay (about
    // 1.9 ns here), while a real routed hop costs pack_die_hop_delay (~0.57 ns on the VM). Slack is in
    // the packer's units, so the crossing is scaled the same way before it is compared with a share.
    g_db.xing_model = g_db.xing * opts.inter_cluster_net_delay / opts.pack_die_hop_delay;

    const AtomNetlist& nl = g_vpr_ctx.atom().nlist;
    size_t nb = nl.blocks().size();
    // Connections inside one molecule (e.g. carry links of an adder chain) are placed together by the
    // pack pattern, so they are neither hops of the budget nor free to cross: weight 0.
    auto same_mol = [&](AtomBlockId a, AtomBlockId b) {
        const t_pack_molecule* m = prepacker.get_atom_molecule(a);
        return m && m == prepacker.get_atom_molecule(b);
    };

    // Longest path, in connections, from a timing startpoint to each combinational block (fin) and
    // from each combinational block to an endpoint (fout). Kahn order; blocks in a loop keep 1.
    vtr::vector<AtomBlockId, int> fin(nb, 1), fout(nb, 1), indeg(nb, 0), outdeg(nb, 0);
    auto comb_fanin = [&](AtomBlockId b, auto&& f) {
        for (AtomPinId p : nl.block_input_pins(b)) {
            AtomNetId n = nl.pin_net(p);
            if (skip_net(nl, n)) continue;
            AtomPinId d = nl.net_driver(n);
            if (d && is_comb(nl, nl.pin_block(d))) f(nl.pin_block(d));
        }
    };
    auto comb_fanout = [&](AtomBlockId b, auto&& f) {
        for (AtomPinId p : nl.block_output_pins(b)) {
            AtomNetId n = nl.pin_net(p);
            if (skip_net(nl, n)) continue;
            for (AtomPinId s : nl.net_sinks(n))
                if (is_comb(nl, nl.pin_block(s))) f(nl.pin_block(s));
        }
    };
    std::deque<AtomBlockId> q;
    for (AtomBlockId b : nl.blocks()) {
        if (!is_comb(nl, b)) continue;
        comb_fanin(b, [&](AtomBlockId) { indeg[b]++; });
        if (indeg[b] == 0) q.push_back(b);
    }
    std::vector<AtomBlockId> order;
    while (!q.empty()) {
        AtomBlockId b = q.front();
        q.pop_front();
        order.push_back(b);
        comb_fanout(b, [&](AtomBlockId s) {
            fin[s] = std::max(fin[s], fin[b] + (same_mol(b, s) ? 0 : 1));
            if (--indeg[s] == 0) q.push_back(s);
        });
    }
    for (auto it = order.rbegin(); it != order.rend(); ++it) {
        AtomBlockId b = *it;
        comb_fanout(b, [&](AtomBlockId s) { fout[b] = std::max(fout[b], fout[s] + (same_mol(b, s) ? 0 : 1)); });
    }

    // With no SDC, VPR times every clock to "as fast as possible": slack = -(arrival), so the worst slack
    // is minus the critical path delay. Budget slack = slack relative to the worst path (0 on it),
    // i.e. how much later this connection could be before it becomes the critical path.
    float worst = 0.f;
    for (AtomNetId net : nl.nets()) {
        if (skip_net(nl, net)) continue;
        for (AtomPinId sink : nl.net_sinks(net)) worst = std::min(worst, timing_info.setup_pin_slack(sink));
    }
    size_t np = nl.pins().size();
    g_db.crit.resize(np, 0.f);
    g_db.tight.resize(np, 0);
    long long n_conn = 0, n_tight = 0;
    std::vector<float> shares;
    for (AtomNetId net : nl.nets()) {
        if (skip_net(nl, net)) continue;
        AtomPinId drv = nl.net_driver(net);
        if (!drv) continue;
        AtomBlockId d = nl.pin_block(drv);
        int up = is_comb(nl, d) ? fin[d] : 0;
        for (AtomPinId sink : nl.net_sinks(net)) {
            AtomBlockId s = nl.pin_block(sink);
            if (same_mol(d, s)) continue;   // not charged: crit 0, not tight
            int hops = up + 1 + (is_comb(nl, s) ? fout[s] : 0);
            float slack = timing_info.setup_pin_slack(sink) - worst;
            g_db.crit[sink] = timing_info.setup_pin_criticality(sink);
            bool tight = !(slack / hops >= g_db.margin * g_db.xing_model);
            g_db.tight[sink] = tight;
            shares.push_back(slack / hops);
            n_conn++;
            n_tight += tight;
        }
    }
    if (!shares.empty()) {
        std::sort(shares.begin(), shares.end());
        auto q = [&](double f) { return shares[std::min(shares.size() - 1, size_t(f * shares.size()))] * 1e12; };
        VTR_LOG("Die budget: slack share per connection [ps] p1 %.0f p10 %.0f p25 %.0f p50 %.0f p75 %.0f p90 %.0f\n",
                q(0.01), q(0.10), q(0.25), q(0.50), q(0.75), q(0.90));
    }
    VTR_LOG("Die budget: worst packer slack %.3f ns (pre-pack estimate)\n", worst * 1e9);
    VTR_LOG("Die budget: fill weight %g\n", g_db.fill_weight);
    VTR_LOG("Die budget: on, crossing %g ps (%g ps in packer units: hop %g ps vs model %g ps), margin %g, soft %g, hard %g: %lld of %lld connections may not cross dies\n",
            g_db.xing * 1e12, g_db.xing_model * 1e12, opts.pack_die_hop_delay * 1e12, opts.inter_cluster_net_delay * 1e12, g_db.margin, g_db.soft_weight, g_db.hard_weight, n_tight, n_conn);
}

void die_budget_cluster_new(const void* cluster) {
    if (g_db.on) g_db.used[cluster] = {0, 0};
}

void die_budget_commit(const void* cluster, const t_pb_graph_node* primitive) {
    if (!g_db.on || !spans_dies(primitive)) return;
    int die = pb_graph_node_layer_offset(*primitive);
    if (die == 0 || die == 1) g_db.used[cluster][die]++;
}

float die_budget_penalty(const void* cluster, const t_pack_molecule* molecule, t_pb_graph_node* const* primitives_list) {
    if (!g_db.on) return 0.f;
    const AtomNetlist& nl = g_vpr_ctx.atom().nlist;
    float cost = 0.f;
    int n_forbidden = 0;
    int size = get_array_size_of_molecule(molecule);
    g_db.n_calls++;
    for (int i = 0; i < size; i++) {
        AtomBlockId blk = molecule->atom_block_ids[i];
        const t_pb_graph_node* prim = primitives_list[i];
        if (!blk || !prim || !spans_dies(prim)) continue;
        int die = pb_graph_node_layer_offset(*prim);
        if (g_db.fill_weight > 0.f && (die == 0 || die == 1)) {
            // Fill one half (die) at a time: the first atoms pick a die by their neighbours, the rest of
            // that group follows into the same half, and only then does the other half start.
            auto it = g_db.used.find(cluster);
            if (it != g_db.used.end() && it->second[die] < it->second[1 - die]) cost += g_db.fill_weight;
        }
        auto charge = [&](AtomBlockId other, AtomPinId sink) {
            if (other == blk) return;
            int od = atom_die(other);
            if (od < 0 || od == die) return;
            cost += g_db.soft_weight * g_db.crit[sink] + (g_db.tight[sink] ? g_db.hard_weight : 0.f);
            if (g_db.tight[sink]) n_forbidden++;
        };
        for (AtomPinId p : nl.block_input_pins(blk)) {   // drivers of this atom
            AtomNetId n = nl.pin_net(p);
            if (skip_net(nl, n) || !nl.net_driver(n)) continue;
            charge(nl.pin_block(nl.net_driver(n)), p);
        }
        for (AtomPinId p : nl.block_output_pins(blk)) {  // sinks of this atom
            AtomNetId n = nl.pin_net(p);
            if (skip_net(nl, n)) continue;
            for (AtomPinId s : nl.net_sinks(n)) charge(nl.pin_block(s), s);
        }
    }
    if (cost > 0.f) g_db.n_penalised++;
    if (g_db.strict && n_forbidden > 0) {
        // Strict budget: refuse a primitive that breaks a budget-tight connection, unless the cluster is still
        // empty (its seed always packs). The packer then tries other molecules for this cluster, and the
        // refused one joins a later cluster where its die has room.
        auto it = g_db.used.find(cluster);
        bool empty = it == g_db.used.end() || (it->second[0] == 0 && it->second[1] == 0);
        if (!empty) { g_db.n_refused++; return HUGE_POSITIVE_FLOAT; }
    }
    static const char* dbg = getenv("DIEB_DEBUG");
    if (dbg && size > 0 && molecule->atom_block_ids[molecule->root]) {
        const std::string& nm = nl.block_name(molecule->atom_block_ids[molecule->root]);
        if (nm.find(dbg) != std::string::npos && primitives_list[molecule->root])
            VTR_LOG("DIEB_DEBUG %s at %s die %d cost %g\n", nm.c_str(), primitives_list[molecule->root]->hierarchical_type_name().c_str(),
                    pb_graph_node_layer_offset(*primitives_list[molecule->root]), cost);
    }
    return cost;
}

void die_budget_report() {
    const AtomNetlist& nl = g_vpr_ctx.atom().nlist;
    long long both = 0, cross = 0, cross_tight = 0, tight = 0, tight_same = 0, tight_other = 0;
    double crit_sum_cross = 0;
    bool have = !g_db.tight.empty();
    for (AtomNetId net : nl.nets()) {
        if (skip_net(nl, net) || !nl.net_driver(net)) continue;
        int dd = atom_die(nl.pin_block(nl.net_driver(net)));
        if (dd < 0) continue;
        for (AtomPinId s : nl.net_sinks(net)) {
            int sd = atom_die(nl.pin_block(s));
            if (sd < 0) continue;
            both++;
            bool t = have && g_db.tight[s];
            tight += t;
            if (sd != dd) {
                if (t) {
                    bool same = root_pb(nl.pin_block(nl.net_driver(net))) == root_pb(nl.pin_block(s));
                    (same ? tight_same : tight_other)++;
                }
                cross++;
                cross_tight += t;
                if (have) crit_sum_cross += g_db.crit[s];
            }
        }
    }
    if (both == 0) return;
    VTR_LOG("Die crossings after packing: %lld of %lld connections between 2-die clusters cross dies (%.1f%%)",
            cross, both, 100.0 * cross / both);
    if (have)
        VTR_LOG("; %lld of %lld budget-tight connections cross; mean criticality of crossing connections %.3f",
                cross_tight, tight, cross ? crit_sum_cross / cross : 0.0);
    VTR_LOG("\n");
    if (have) VTR_LOG("Die crossings: budget-tight crossings inside one cluster %lld, between clusters %lld\n", tight_same, tight_other);
    if (g_db.on)
        VTR_LOG("Die budget: %lld of %lld primitive choices carried a die penalty, %lld refused (strict)\n", g_db.n_penalised, g_db.n_calls, g_db.n_refused);
}
