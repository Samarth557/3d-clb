module t(input clk, input [47:0] a, b, c, output reg [47:0] y, output reg lt);
reg [47:0] acc;
always @(posedge clk) begin acc <= acc + a; y <= (a + b) - c + acc; lt <= a < b; end
endmodule
