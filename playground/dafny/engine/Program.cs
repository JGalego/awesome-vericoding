using System.CommandLine;
using System.Reflection;
using System.Runtime.InteropServices.JavaScript;
using Microsoft.Dafny;

return;

public static partial class Engine {
  private const string Solver = "/z3";
  private const string Prelude = "/DafnyPrelude.bpl";
  private static bool hooked;

  // The version of z3-solver in ../package.json.
  private static readonly Version SolverVersion = new(4, 12, 1);

  /// Verifies one program and returns what Dafny printed, then a last line
  /// "exit N". The command line, options and defaults are `dafny verify`'s own.
  /// The pipeline behind them is Dafny's synchronous one: the one `dafny
  /// verify` uses hangs without threads. Verdicts agree (see ../test), though
  /// a few messages are worded differently.
  [JSExport]
  [return: JSMarshalAs<JSType.Promise<JSType.String>>]
  public static async Task<string> Verify(string source) {
    var output = new StringWriter();
    try {
      Hook();
      File.WriteAllText("/input.dfy", source);
      // Dafny insists on a solver executable. Ours is never run.
      File.WriteAllText(Solver, "");
      using (var prelude = File.Create(Prelude)) {
        typeof(Engine).Assembly.GetManifestResourceStream("DafnyPrelude.bpl")!.CopyTo(prelude);
      }
      var exit = await DafnyBackwardsCompatibleCli.MainWithWriters(output, output, TextReader.Null,
        ["verify", "/input.dfy", "--cores", "1", "--solver-path", Solver]);
      output.WriteLine($"exit {exit}");
    } catch (Exception e) {
      output.WriteLine(e.ToString());
    }
    return output.ToString();
  }

  // Parts of Dafny ask for a default set of options, which it builds by the
  // same DLL lookup (and by reading Console.In, which a browser lacks). Put a
  // ready one where it caches it. A new Dafny version that moves the field
  // fails here, loudly.
  private static void SetDefaultOptions() {
    var defaults = new DafnyOptions(TextReader.Null, TextWriter.Null, TextWriter.Null) {
      TheProverFactory = new Microsoft.Boogie.SMTLib.Factory()
    };
    defaults.ApplyDefaultOptions();
    Field("defaultImmutableOptions").SetValue(null, defaults);
  }

  // Dafny runs the solver to ask its version, then caches the answer by path.
  // Fill in the cache: there is no process to run.
  private static void SetSolverVersion() {
    var versions = (System.Collections.Concurrent.ConcurrentDictionary<string, Version>)
      Field("z3VersionPerPath").GetValue(null)!;
    versions[Solver] = SolverVersion;
  }

  private static FieldInfo Field(string name) =>
    typeof(DafnyOptions).GetField(name, BindingFlags.NonPublic | BindingFlags.Static | BindingFlags.Instance)
    ?? throw new MissingFieldException("DafnyOptions." + name);

  private static void Hook() {
    if (hooked) {
      return;
    }
    SetDefaultOptions();
    SetSolverVersion();
    var verify = DafnyNewCli.RootCommand.Subcommands.Single(c => c.Name == "verify");

    // Boogie loads its solver backend from a DLL beside its own, and assemblies
    // in a browser have no folder. Setting it as an option runs early enough.
    var backend = new Option<bool>("--in-browser") { IsHidden = true };
    DafnyOptions.RegisterLegacyBinding(backend,
      (options, _) => options.TheProverFactory = new Microsoft.Boogie.SMTLib.Factory());
    verify.AddOption(backend);

    // Boogie would start a Z3 process. Give it Z3 in WebAssembly instead.
    DafnyNewCli.SetHandlerUsingDafnyOptionsContinuation(verify, async (options, _) => {
      options.CreateSolver = (_, _) => new Z3Solver();
      options.DafnyPrelude = Prelude;
      // Verify only: compile nothing and write no target code.
      options.Compile = false;
      options.SpillTargetCode = 0;
      return await SynchronousCliCompilation.Run(options);
    });
    hooked = true;
  }
}
