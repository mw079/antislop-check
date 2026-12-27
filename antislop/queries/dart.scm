; debug: debugger\(\);?
; null: null
; print: print|debugPrint
; exact: \bexpect\(.*, *(equals\(|["'\d\[{]|true|false)
; skip: markTestSkipped
; skips_all: @Skip\(
; skipped: \bskip *: *[\w"']
; wrap: void f()
; wait: delayed
; declare: final|const|var
; anything: \b(dynamic|Object)\b

[(comment) (documentation_comment)] @comment
((function_signature name: (_) @function.name (formal_parameter_list) @function.parameters) @function . (function_body) @function.body)
((method_signature (function_signature name: (_) @function.name (formal_parameter_list) @function.parameters)) @function . (function_body) @function.body)
(class_definition name: (_) @scope.name body: (_) @scope.body) @scope
((expression_statement (identifier) @_f . (selector (argument_part (arguments . (argument (_) @scope.name) (argument (function_expression body: (_) @scope.body)))))) @scope (#eq? @_f "group"))
((expression_statement (identifier) @scope.name . (selector (argument_part (arguments (argument (function_expression body: (_) @scope.body)))))) @scope (#eq? @scope.name "setUp"))
((expression_statement (identifier) @_f . (selector (argument_part (arguments . (argument (_) @test.name) (argument (function_expression body: (_) @test.body)))))) @test (#match? @_f "^(test|testWidgets)$"))
([(expression_statement) (function_expression_body)] @assert (#match? @assert "^(=> *)?(await )?(expect|verify|fail)\\w*\\("))
(try_statement body: (_) @handler.tried . (catch_clause) @handler . (block) @handler.body)
((try_statement body: (_) @handler.tried (type_identifier) @_t @handler . (catch_clause)? . (block) @handler.body) (#any-of? @_t "Exception" "Object"))
([(import_specification (configurable_uri) @import) (library_export (configurable_uri) @import)] (#match? @import "package:"))
((comment) @silenced (#match? @silenced "ignore_for_file: *type=lint"))
((function_signature name: (_) @reachable) (#not-match? @reachable "^_"))
((annotation) . (method_signature (function_signature name: (_) @reachable)))
(block [(return_statement) (break_statement) (continue_statement) (expression_statement (throw_expression))] . [(expression_statement) (local_variable_declaration) (if_statement) (return_statement)] @unreachable)
([(import_specification (configurable_uri) @file) (library_export (configurable_uri) @file)] (#not-match? @file ":"))
