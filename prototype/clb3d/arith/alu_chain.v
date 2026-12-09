// Map yosys $alu cells onto chains of the VPR `adder` primitive.
// One chain segment fits in one cluster: SEG adder cells. A segment that takes a carry from the
// segment below starts with an "injector" cell (a=b=carry, cin=0 -> cout=carry); a segment that
// passes its carry on ends with an "extractor" cell (a=b=0, cin=carry -> sumout=carry), whose
// sumout leaves the cluster through normal routing. So a segment holds SEG-2 data bits at most.
`ifndef NOCONST
`define NOCONST 0
`endif
`ifndef NOCHAIN
`define NOCHAIN 0
`endif
`ifndef NOBRK
`define NOBRK 0
`endif
(* techmap_celltype = "$alu" *)
module _80_alu_chain (A, B, CI, BI, X, Y, CO);
  parameter A_SIGNED = 0;
  parameter B_SIGNED = 0;
  parameter A_WIDTH = 1;
  parameter B_WIDTH = 1;
  parameter Y_WIDTH = 1;
  parameter _TECHMAP_CONSTMSK_CI_ = 0;
  parameter _TECHMAP_CONSTVAL_CI_ = 0;
  parameter _TECHMAP_CONSTMSK_A_ = 0;
  parameter _TECHMAP_CONSTMSK_B_ = 0;
  input [A_WIDTH-1:0] A;
  input [B_WIDTH-1:0] B;
  input CI, BI;
  output [Y_WIDTH-1:0] X, Y, CO;
  localparam D = `SEG - 2;                       // data bits per segment
  localparam NSEG = (Y_WIDTH + D - 1) / D;
  localparam CI_ZERO = _TECHMAP_CONSTMSK_CI_ && !_TECHMAP_CONSTVAL_CI_;
  // rules for what stays in LUTs:
  //  MINW    : adds narrower than MINW bits
  //  NOCONST : adds with one operand fully constant (incrementers, +k, compare-to-constant);
  //            a LUT tree does these in about two levels, a chain has to ripple
  //  NOBRK   : adds that need more than one segment (the carry would leave the cluster)
  localparam A_CONST = &(_TECHMAP_CONSTMSK_A_ | {A_WIDTH{1'b0}});
  localparam B_CONST = &(_TECHMAP_CONSTMSK_B_ | {B_WIDTH{1'b0}});
  wire _TECHMAP_FAIL_ = (Y_WIDTH < `MINW) || (`NOCONST && (A_CONST || B_CONST))
                        || (`NOBRK && Y_WIDTH > `SEG - 2) || `NOCHAIN;   // NOCHAIN: second pass of FFONLY leaves all in LUTs
  wire [Y_WIDTH-1:0] AA, BB;
  wire [Y_WIDTH-1:0] B0;
  // extend (sign or zero) or cut A and B to Y_WIDTH; plain Verilog, no internal $pos cell
  // (yosys 0.45 rejects a $pos made here when A is wider than Y)
  generate
    if (A_SIGNED) begin : sa assign AA = $signed(A); end else begin : ua assign AA = A; end
    if (B_SIGNED) begin : sb assign B0 = $signed(B); end else begin : ub assign B0 = B; end
  endgenerate
  assign BB = BI ? ~B0 : B0;
  assign X = AA ^ BB;
  wire [NSEG:0] segc;                            // carry between segments (through routing)
  assign segc[0] = CI;
  genvar s, j;
  generate for (s = 0; s < NSEG; s = s + 1) begin : seg
    localparam LO = s * D;
    localparam HI = (LO + D < Y_WIDTH) ? LO + D - 1 : Y_WIDTH - 1;
    localparam N = HI - LO + 1;
    wire [N:0] k;
    if (s == 0 && CI_ZERO) begin : noinj
      assign k[0] = 1'b0;
    end else begin : inj
      clb3d_adder injector (.a(segc[s]), .b(segc[s]), .cin(1'b0), .cout(k[0]));
    end
    for (j = 0; j < N; j = j + 1) begin : bit
      clb3d_adder add (.a(AA[LO+j]), .b(BB[LO+j]), .cin(k[j]), .cout(k[j+1]), .sumout(Y[LO+j]));
      // carry out of this bit, rebuilt from signals that leave the chain (unused ones are swept)
      assign CO[LO+j] = (AA[LO+j] & BB[LO+j]) | ((AA[LO+j] ^ BB[LO+j]) & (Y[LO+j] ^ AA[LO+j] ^ BB[LO+j]));
    end
    if (s < NSEG - 1) begin : ext
      clb3d_adder extractor (.a(1'b0), .b(1'b0), .cin(k[N]), .sumout(segc[s+1]));
    end
  end endgenerate
endmodule
