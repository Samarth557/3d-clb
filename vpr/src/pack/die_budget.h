#ifndef DIE_BUDGET_H
#define DIE_BUDGET_H
/**
 * @file die_budget.h
 * Die-aware packing with a slack budget, for clusters that span two device layers (dies).
 *
 * In a cluster that spans both dies (e.g. the clb3d "h3d" CLB: half 0 on die 0, half 1 on die 1),
 * the packer's choice of primitive decides the die of every atom, and placement cannot change it.
 * Stock VPR picks among equal-cost primitives in an arbitrary order, so the LUTs of one critical path
 * land on alternating dies and each hop pays a die crossing.
 *
 * Budget rule: every atom connection gets a share of its path's slack,
 *     budget = setup slack of the sink pin / number of connections on the longest path through it.
 * A connection may cross dies only if budget >= margin * crossing delay. When the packer chooses a
 * primitive for an atom, every already-packed neighbour on the other die costs
 *     soft_weight * criticality          (always; a mild "stay with your neighbours" pull)
 *   + hard_weight                        (if that connection's budget does not allow a crossing).
 * The hard weight dominates every stock primitive cost, so a primitive on the right die is taken
 * whenever one is free; otherwise packing goes on as before (the budget never blocks packing).
 * Only atoms inside clusters that span more than one layer are affected; single-layer
 * architectures pack exactly as before.
 */
#include "atom_netlist_fwd.h"
#include "physical_types.h"
#include "timing_info_fwd.h"
#include "vpr_types.h"

struct t_pack_molecule;

/// Set up the budget from the packer's initial timing analysis (no-op unless --pack_die_budget on).
class Prepacker;
void die_budget_init(const t_packer_opts& packer_opts, const SetupTimingInfo& timing_info, const Prepacker& prepacker);

/// 1 if this sink pin's budget does not allow a die crossing, 0 if it does, -1 if the budget is off.
int die_budget_tight(AtomPinId sink);

/// True when the budget is on.
bool die_budget_enabled();

/// Extra cost of placing the molecule's atoms at these primitives (0 when off).
float die_budget_penalty(const void* cluster, const t_pack_molecule* molecule, t_pb_graph_node* const* primitives_list);

/// A new cluster's placement stats were allocated / a primitive was committed in it (for --pack_die_fill_weight).
void die_budget_cluster_new(const void* cluster);
void die_budget_commit(const void* cluster, const t_pb_graph_node* primitive);

/// After packing: log how many connections cross dies, split by whether the budget allowed it.
void die_budget_report();

#endif
