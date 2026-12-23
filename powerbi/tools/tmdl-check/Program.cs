using System; using System.Linq; using Microsoft.AnalysisServices.Tabular;
var db = TmdlSerializer.DeserializeDatabaseFromFolder(args[0]);
var m = db.Model;
var r = m.Validate();
Console.WriteLine($"TMDL parsed by Microsoft TmdlSerializer: {m.Tables.Count} tables, {m.Tables.Sum(t=>t.Measures.Count)} measures, {m.Relationships.Count} relationships, {m.Roles.Count} roles");
Console.WriteLine($"Validation messages: {r.Errors.Count}");
foreach (var e in r.Errors) Console.WriteLine(e.Message);
return r.ContainsErrors ? 1 : 0;
