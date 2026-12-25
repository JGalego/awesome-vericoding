module Shapes {
  trait Shape {
    function Area(): nat
  }
  class Square extends Shape {
    const side: nat
    constructor (s: nat)
      ensures side == s
    {
      side := s;
    }
    function Area(): nat { side * side }
  }
}

module Client {
  import opened Shapes
  method M() {
    var s := new Square(3);
    assert s.Area() == 9;
  }
}
