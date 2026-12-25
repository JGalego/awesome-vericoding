function Pow(b: nat, e: nat): nat {
  if e == 0 then 1 else b * Pow(b, e - 1)
}

lemma PowAdd(b: nat, m: nat, n: nat)
  ensures Pow(b, m + n) == Pow(b, m) * Pow(b, n)
{
  if m != 0 {
    PowAdd(b, m - 1, n);
    assert m + n - 1 == (m - 1) + n;
  }
}

lemma Square(x: int)
  ensures x * x >= 0
{}
