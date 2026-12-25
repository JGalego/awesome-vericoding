lemma L(x: real)
  requires x > 0.0
  ensures x / x == 1.0
{}

lemma C(a: int, b: int)
  ensures (a + b) * 2 == a * 2 + b * 2
{
  calc {
    (a + b) * 2;
  == a * 2 + b * 2;
  }
}
