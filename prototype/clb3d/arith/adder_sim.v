module clb3d_adder(input a, input b, input cin, output cout, output sumout);
assign {cout, sumout} = a + b + cin;
endmodule
