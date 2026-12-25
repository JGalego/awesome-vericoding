import { StreamLanguage } from "@codemirror/language";
import { clike } from "@codemirror/legacy-modes/mode/clike";

const words = (list) => Object.fromEntries(list.split(" ").map((word) => [word, true]));

export const dafny = StreamLanguage.define(clike({
  name: "dafny",
  keywords: words(
    "abstract as assert assume break by calc case class codatatype const constructor continue " +
    "datatype decreases else ensures exists expect export extends false for forall fresh function " +
    "ghost greatest if import in include invariant is iterator label least lemma match method " +
    "modifies modify module new newtype null old opened predicate print provides reads refines " +
    "requires return returns reveal reveals static then this trait true twostate type " +
    "unchanged var while witness yield yields"),
  types: words("array array2 array3 bool char imap int iset map multiset nat object ORDINAL real seq set string"),
  atoms: words("true false null"),
}));
