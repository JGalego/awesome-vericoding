// .NET in a browser lacks two things that Dafny and Boogie use:
//   - threads: they start their own, to get bigger stacks, so each request for
//     such a pool gets .NET's default scheduler instead;
//   - console colours: Boogie sets one while printing an error, so those calls
//     do nothing.
// These are the only changes made to their code.
//
// Usage: patch <output directory> <assembly>...
using Mono.Cecil;
using Mono.Cecil.Cil;

var outputDirectory = args[0];
Directory.CreateDirectory(outputDirectory);
var total = 0;

foreach (var path in args.Skip(1)) {
  using var module = ModuleDefinition.ReadModule(path);
  var scheduler = module.GetTypeReferences()
    .Single(t => t.FullName == "System.Threading.Tasks.TaskScheduler");
  var getDefault = new MethodReference("get_Default", scheduler, scheduler);

  var replaced = 0;
  foreach (var method in module.GetTypes().SelectMany(t => t.Methods).Where(m => m.HasBody)) {
    var il = method.Body.GetILProcessor();
    foreach (var call in method.Body.Instructions.ToList()) {
      if (call.OpCode != OpCodes.Call || call.Operand is not MethodReference target) {
        continue;
      }
      // Each call is rewritten in place, so that jumps to it still land.
      switch (target.DeclaringType.Name, target.Name) {
        case ("CustomStackSizePoolTaskScheduler", "Create"):
          // Create takes a stack size and a thread count: drop both.
          Replace(call, OpCodes.Pop);
          var pop = il.Create(OpCodes.Pop);
          il.InsertAfter(call, pop);
          il.InsertAfter(pop, il.Create(OpCodes.Call, getDefault));
          break;
        case ("Console", "get_ForegroundColor"):
          Replace(call, OpCodes.Ldc_I4_7);
          break;
        case ("Console", "set_ForegroundColor"):
          Replace(call, OpCodes.Pop);
          break;
        case ("Console", "ResetColor"):
          Replace(call, OpCodes.Nop);
          break;
        default:
          continue;
      }
      replaced++;
    }
  }

  module.Write(Path.Combine(outputDirectory, Path.GetFileName(path)));
  Console.WriteLine($"patch: {Path.GetFileName(path)}: {replaced} replaced");
  total += replaced;
}

// Finding nothing means a new version works differently: stop and look.
return total > 0 ? 0 : 1;

static void Replace(Instruction instruction, OpCode opCode) {
  instruction.OpCode = opCode;
  instruction.Operand = null;
}
