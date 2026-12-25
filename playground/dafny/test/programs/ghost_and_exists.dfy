predicate Sorted(a: seq<int>) {
  forall i, j :: 0 <= i < j < |a| ==> a[i] <= a[j]
}

method Max(a: seq<int>) returns (m: int)
  requires |a| > 0
  ensures exists i :: 0 <= i < |a| && a[i] == m
  ensures forall i :: 0 <= i < |a| ==> a[i] <= m
{
  m := a[0];
  for k := 1 to |a|
    invariant exists i :: 0 <= i < k && a[i] == m
    invariant forall i :: 0 <= i < k ==> a[i] <= m
  {
    if a[k] > m { m := a[k]; }
  }
}
