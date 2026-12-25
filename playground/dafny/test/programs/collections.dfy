method M() {
  var s := {1, 2, 3};
  var m := map[1 := "a", 2 := "b"];
  var ms := multiset{1, 1, 2};
  assert |s| == 3 && 2 in s;
  assert m[1] == "a" && 3 !in m;
  assert ms[1] == 2;
  assert forall x :: x in s ==> x > 0;
  var t := set x | x in s && x % 2 == 1;
  assert t == {1, 3};
}
