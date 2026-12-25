function Half(x: nat): nat
  requires x % 2 == 0
{ x / 2 }

method M() {
  var y := Half(3);
}
