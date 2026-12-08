#!/usr/bin/env python3
"""Give LaZagna's dsp_bram template a carry chain (an "arithmetic CLB").

What it changes (all inside <models> and <complexblocklist>, so the arch-XML scope rule holds):
  1. <models>: adds VTR's `adder` primitive (a, b, cin -> sumout, cout).
  2. fle: adds a carry-in pin (cin), a carry-out pin (cout) and a second mode, "arithmetic",
     copied from VTR's k6_frac_N10_frac_chain arch: two 4-LUTs feed the adder's a and b, the
     adder's sum can be registered, and cin/cout pass straight through. 1 adder bit per fle.
  3. clb: links clb.cin -> fle[0].cin, fle[i].cout -> fle[i+1].cin, fle[9].cout -> clb.cout (a
     10-bit chain per cluster). VPR only treats a pack pattern as a variable-length carry chain when
     it reaches the cluster's own pins, so the clb (pb_type and tile) gets cin/cout pins. They are
     ordinary routed pins: <directlist> is frozen, so there is no dedicated cluster-to-cluster carry. Synthesis
     (alu_chain.v) cuts long adders into cluster-sized segments that pass the carry on through
     normal routing.
Delays are VTR's (40 nm, same family as the template): 4-LUT 195 ps, adder a/b -> sum/cout 300 ps,
cin -> cout 10 ps, cin -> sum 300 ps, sum -> fle out 25 ps.

Usage: add_arith.py TEMPLATE.xml OUT.xml
"""
import sys

ADDER_MODEL = '''    <model name="clb3d_adder">
      <input_ports>
        <port name="a" combinational_sink_ports="sumout cout"/>
        <port name="b" combinational_sink_ports="sumout cout"/>
        <port name="cin" combinational_sink_ports="sumout cout"/>
      </input_ports>
      <output_ports>
        <port name="cout"/>
        <port name="sumout"/>
      </output_ports>
    </model>
  </models>'''

ARITH_MODE = '''        <!-- arithmetic mode (carry chain), after VTR k6_frac_N10_frac_chain -->
        <mode name="arithmetic">
          <pb_type name="arithmetic" num_pb="1">
            <input name="in" num_pins="4"/>
            <input name="cin" num_pins="1"/>
            <output name="out" num_pins="1"/>
            <output name="cout" num_pins="1"/>
            <clock name="clk" num_pins="1"/>
            <pb_type name="lut4" blif_model=".names" num_pb="2" class="lut">
              <input name="in" num_pins="4" port_class="lut_in"/>
              <output name="out" num_pins="1" port_class="lut_out"/>
              <delay_matrix type="max" in_port="lut4.in" out_port="lut4.out">
                195e-12
                195e-12
                195e-12
                195e-12
              </delay_matrix>
            </pb_type>
            <pb_type name="adder" blif_model=".subckt clb3d_adder" num_pb="1">
              <input name="a" num_pins="1"/>
              <input name="b" num_pins="1"/>
              <input name="cin" num_pins="1"/>
              <output name="cout" num_pins="1"/>
              <output name="sumout" num_pins="1"/>
              <delay_constant max="0.3e-9" in_port="adder.a" out_port="adder.sumout"/>
              <delay_constant max="0.3e-9" in_port="adder.b" out_port="adder.sumout"/>
              <delay_constant max="0.3e-9" in_port="adder.cin" out_port="adder.sumout"/>
              <delay_constant max="0.3e-9" in_port="adder.a" out_port="adder.cout"/>
              <delay_constant max="0.3e-9" in_port="adder.b" out_port="adder.cout"/>
              <delay_constant max="0.01e-9" in_port="adder.cin" out_port="adder.cout"/>
            </pb_type>
            <pb_type name="ff" blif_model=".latch" num_pb="1" class="flipflop">
              <input name="D" num_pins="1" port_class="D"/>
              <output name="Q" num_pins="1" port_class="Q"/>
              <clock name="clk" num_pins="1" port_class="clock"/>
              <T_setup value="80.2421e-12" port="ff.D" clock="clk"/>
              <T_clock_to_Q max="150.7579e-12" port="ff.Q" clock="clk"/>
            </pb_type>
            <interconnect>
              <direct name="clock" input="arithmetic.clk" output="ff.clk"/>
              <direct name="lut_in1" input="arithmetic.in[3:0]" output="lut4[0:0].in[3:0]"/>
              <direct name="lut_in2" input="arithmetic.in[3:0]" output="lut4[1:1].in[3:0]"/>
              <direct name="lut_to_add1" input="lut4[0:0].out" output="adder.a"/>
              <direct name="lut_to_add2" input="lut4[1:1].out" output="adder.b"/>
              <direct name="add_to_ff" input="adder.sumout" output="ff.D">
                <pack_pattern name="chain" in_port="adder.sumout" out_port="ff.D"/>
              </direct>
              <direct name="carry_in" input="arithmetic.cin" output="adder.cin">
                <pack_pattern name="chain" in_port="arithmetic.cin" out_port="adder.cin"/>
              </direct>
              <direct name="carry_out" input="adder.cout" output="arithmetic.cout">
                <pack_pattern name="chain" in_port="adder.cout" out_port="arithmetic.cout"/>
              </direct>
              <mux name="sumout" input="ff.Q adder.sumout" output="arithmetic.out">
                <delay_constant max="25e-12" in_port="adder.sumout" out_port="arithmetic.out"/>
                <delay_constant max="45e-12" in_port="ff.Q" out_port="arithmetic.out"/>
              </mux>
            </interconnect>
          </pb_type>
          <interconnect>
            <direct name="direct1" input="fle.in[3:0]" output="arithmetic.in"/>
            <direct name="carry_in" input="fle.cin" output="arithmetic.cin">
              <pack_pattern name="chain" in_port="fle.cin" out_port="arithmetic.cin"/>
            </direct>
            <direct name="carry_out" input="arithmetic.cout" output="fle.cout">
              <pack_pattern name="chain" in_port="arithmetic.cout" out_port="fle.cout"/>
            </direct>
            <direct name="direct2" input="arithmetic.out" output="fle.out[0:0]"/>
            <direct name="direct3" input="fle.clk" output="arithmetic.clk"/>
          </interconnect>
        </mode>
'''

CHAIN = '''        <direct name="carry_in" input="clb.cin" output="fle[0:0].cin">
          <pack_pattern name="chain" in_port="clb.cin" out_port="fle[0:0].cin"/>
        </direct>
        <direct name="carry_link" input="fle[8:0].cout" output="fle[9:1].cin">
          <pack_pattern name="chain" in_port="fle[8:0].cout" out_port="fle[9:1].cin"/>
        </direct>
        <direct name="carry_out" input="fle[9:9].cout" output="clb.cout">
          <pack_pattern name="chain" in_port="fle[9:9].cout" out_port="clb.cout"/>
        </direct>
'''


def sub1(s, old, new):
    if s.count(old) != 1:
        sys.exit(f"ERROR: expected exactly one match for: {old[:60]!r}")
    return s.replace(old, new)


def main():
    x = open(sys.argv[1]).read()
    x = sub1(x, "  </models>", ADDER_MODEL)
    x = sub1(x, '''<pb_type name="fle" num_pb="10">
        <input name="in" num_pins="6"/>
        <output name="out" num_pins="1"/>''', '''<pb_type name="fle" num_pb="10">
        <input name="in" num_pins="6"/>
        <input name="cin" num_pins="1"/>
        <output name="out" num_pins="1"/>
        <output name="cout" num_pins="1"/>''')
    x = sub1(x, "        <!-- 6-LUT mode definition end -->\n", "        <!-- 6-LUT mode definition end -->\n" + ARITH_MODE)
    x = sub1(x, '''        <complete name="clks" input="clb.clk" output="fle[9:0].clk">''', CHAIN + '''        <complete name="clks" input="clb.clk" output="fle[9:0].clk">''')
    # clb pb_type and tile: carry pins (cin enters at the bottom, cout leaves at the top)
    x = sub1(x, '''<pb_type name="clb">
      <input name="I" num_pins="40" equivalent="full"/>
      <output name="O" num_pins="10" equivalent="none"/>''', '''<pb_type name="clb">
      <input name="I" num_pins="40" equivalent="full"/>
      <input name="cin" num_pins="1"/>
      <output name="O" num_pins="10" equivalent="none"/>
      <output name="cout" num_pins="1"/>''')
    x = sub1(x, '''        <input name="I" num_pins="40" equivalent="full"/>
        <output name="O" num_pins="10" equivalent="none"/>''', '''        <input name="I" num_pins="40" equivalent="full"/>
        <input name="cin" num_pins="1"/>
        <output name="O" num_pins="10" equivalent="none"/>
        <output name="cout" num_pins="1"/>''')
    x = sub1(x, '<loc side="top">clb.O[3:5] clb.I[10:19]</loc>', '<loc side="top">clb.O[3:5] clb.I[10:19] clb.cout</loc>')
    x = sub1(x, '<loc side="bottom">clb.O[8:9] clb.I[30:39]</loc>', '<loc side="bottom">clb.O[8:9] clb.I[30:39] clb.cin</loc>')
    open(sys.argv[2], "w").write(x)
    print("wrote", sys.argv[2])


if __name__ == "__main__":
    main()
