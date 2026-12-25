method M(x: bv8, y: bv8) {
  assert x & y == y & x;
  assert (x ^ x) == 0;
  assert x + 1 > x;
}
