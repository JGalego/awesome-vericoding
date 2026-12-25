// The functions the engine imports as "z3". Each solver gets its own context,
// which keeps declarations between calls just as a Z3 process would.
export function z3Imports(Z3) {
  const contexts = new Map();
  let nextId = 0;
  function close(id) {
    const context = contexts.get(id);
    if (context !== undefined) {
      contexts.delete(id);
      Z3.del_context(context);
    }
  }
  return {
    open() {
      const config = Z3.mk_config();
      contexts.set(++nextId, Z3.mk_context(config));
      Z3.del_config(config);
      return nextId;
    },
    async eval(id, commands) {
      return await Z3.eval_smtlib2_string(contexts.get(id), commands);
    },
    close,
    // Boogie does not close every solver; call this between programs.
    closeAll() {
      [...contexts.keys()].forEach(close);
    },
  };
}
