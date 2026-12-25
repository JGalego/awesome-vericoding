datatype List<T> = Nil | Cons(head: T, tail: List<T>)

function Length<T>(l: List<T>): nat {
  match l case Nil => 0 case Cons(_, t) => 1 + Length(t)
}

function Append<T>(a: List<T>, b: List<T>): List<T> {
  match a case Nil => b case Cons(h, t) => Cons(h, Append(t, b))
}

lemma AppendLength<T>(a: List<T>, b: List<T>)
  ensures Length(Append(a, b)) == Length(a) + Length(b)
{}

lemma AppendAssoc<T>(a: List<T>, b: List<T>, c: List<T>)
  ensures Append(Append(a, b), c) == Append(a, Append(b, c))
{}
