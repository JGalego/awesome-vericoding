using System.Runtime.InteropServices.JavaScript;
using System.Text;
using Microsoft.Boogie;
using Microsoft.Boogie.SMTLib;
using SMTLib;

/// Boogie normally talks to a Z3 process. A browser has none, so this sends the
/// same SMT-LIB text to Z3 compiled to WebAssembly, through JavaScript.
partial class Z3Solver : SMTLibSolver {
  [JSImport("open", "z3")] private static partial int Open();
  [JSImport("eval", "z3")]
  [return: JSMarshalAs<JSType.Promise<JSType.String>>]
  private static partial Task<string> Eval(int context, string commands);
  [JSImport("close", "z3")] private static partial void Release(int context);

  // Printed after every batch so that we know where Z3's answer ends.
  private const string End = "awesome-vericoding-end";

  private readonly int context = Open();
  private readonly StringBuilder pending = new();
  private bool closed;
  private Action<string>? onError;

  public override event Action<string>? ErrorHandler {
    add => onError += value;
    remove => onError -= value;
  }

  public override void AddErrorHandler(Action<string> handler) => onError += handler;

  // Commands that need no answer are held back and sent with the next request.
  public override void Send(string command) => pending.AppendLine(command);

  public override void NewProblem(string descriptiveName) { }

  public override Task PingPong() => Task.CompletedTask;

  public override void Close() {
    if (!closed) {
      closed = true;
      Release(context);
    }
  }

  public override async Task<SExpr> SendRequest(string request, CancellationToken cancellationToken) {
    var responses = await Flush(request, cancellationToken);
    return responses.Count > 0 ? responses[^1] : null!;
  }

  public override async Task<IReadOnlyList<SExpr>> SendRequestsAndCloseInput(
    IReadOnlyList<string> requests, CancellationToken cancellationToken) {
    var responses = await Flush(string.Join("\n", requests), cancellationToken);
    Close();
    return responses;
  }

  private async Task<List<SExpr>> Flush(string request, CancellationToken cancellationToken) {
    cancellationToken.ThrowIfCancellationRequested();
    pending.AppendLine(request).AppendLine($"(echo \"{End}\")");
    var commands = pending.ToString();
    pending.Clear();
    var output = await Eval(context, commands);

    var parser = new SExprParser();
    parser.ErrorHandler += message => onError?.Invoke(message);
    foreach (var line in output.Split('\n')) {
      parser.AddLine(line);
    }

    var responses = new List<SExpr>();
    await foreach (var response in parser.ParseSExprs(true)) {
      if (response.Name == End) {
        break;
      }
      if (response.Name == "error") {
        onError?.Invoke(response.ToString());
        continue;
      }
      responses.Add(response);
    }
    return responses;
  }
}
