; null: null|undefined
; print: console\.\w+
; exact: \.(toBe|toEqual|toStrictEqual|is|deepEqual|strictEqual|toHaveBeenCalledWith)\(
; module_mock: \b(vi|jest)\.mock\(
; mock: (?<!console, .error.\))(?<!console, .warn.\))(?<!console, .log.\))\.mock(Return|Resolved|Rejected|Implementation)\w*\(|\bsinon\.(stub|mock|fake)
; skipped: ^x(it|test|describe)\b|^\w+(\.\w+)*\.(skip|todo|failing|fails|fixme)\b|\.(skip|todo)If\(true\)|\.runIf\(false\)|, *\{[^{}]*\bskip: *true
; skip: (t|this)\.skip
; suppress: @ts-(?:ignore|nocheck)|eslint-disable(?:-next-line|-line)?$
; debug: debugger;?|console\.log\(\{ *\w+(, \w+)* *\}\);?
; plumbing: \.toBe(Defined|Truthy)\(
; wait: delay|wait
; declare: const|let|var
; wraps: throw

(comment) @comment
([(function_declaration name: (_) @function.name body: (_) @function.body) (generator_function_declaration name: (_) @function.name body: (_) @function.body)] @function)
(method_definition name: (_) @function.name body: (statement_block) @function.body) @function
(variable_declarator name: (identifier) @function.name value: [(arrow_function body: (statement_block) @function.body) (function_expression body: (_) @function.body)]) @function
(class_body (_ (property_identifier) @function.name value: [(arrow_function body: (statement_block) @function.body) (function_expression body: (_) @function.body)]) @function)
(assignment_expression left: (member_expression property: (_) @function.name @reachable) right: [(arrow_function body: (statement_block) @function.body) (function_expression body: (_) @function.body)]) @function
((call_expression function: (_) @_t arguments: (arguments . (_) @scope.name (_ body: (_) @scope.body))) @scope (#match? @_t "^(x?(describe|context|suite)|test\\.describe)(\\.\\w+)*(\\.each\\b|$)"))
((call_expression function: (identifier) @scope.name arguments: (arguments . (_ body: (_) @scope.body))) @scope (#match? @scope.name "^before(Each|All)?$"))
((call_expression function: (_) @_t arguments: (arguments . (_) @test.name (_ body: (_) @test.body))) @test (#match? @_t "^(x|Deno\\.)?(it|test)(\\.\\w+)*(\\.(each|skipIf|todoIf|runIf)\\b|$)") (#not-match? @_t "\\.(describe|step|use|before|after)"))
((call_expression function: (_) @_f) @assert (#match? @_f "^(expect|assert|t\\.)|\\.(should(\\.\\w+)*|expect)$") (#not-match? @_f "^expect\\.(any|not|\\w+(Containing|Matching)|extend)"))
(try_statement body: (_) @handler.tried handler: (catch_clause body: (statement_block) @handler.body) @handler)
((call_expression function: (member_expression object: (_) @handler.tried property: (_) @_c) arguments: (arguments . (_ body: (statement_block) @handler.body) .)) @handler (#eq? @_c "catch"))
([(import_statement source: (string (string_fragment) @import)) (export_statement source: (string (string_fragment) @import))])
((call_expression function: [(identifier) (import)] @_r arguments: (arguments . (string (string_fragment) @import))) (#match? @_r "^(require|import)$"))
(export_statement [(function_declaration name: (_) @reachable) (lexical_declaration (variable_declarator name: (_) @reachable))])
(object (method_definition name: (_) @reachable))
[(class_declaration (class_heritage) body: (class_body (method_definition name: (_) @reachable))) (class (class_heritage) body: (class_body (method_definition name: (_) @reachable)))]
((method_definition name: (_) @reachable) (#eq? @reachable "constructor"))
([(import_clause (identifier) @imported) (namespace_import (identifier) @imported) (import_specifier !alias name: (identifier) @imported) (import_specifier alias: (identifier) @imported)] (#not-eq? @imported "React"))
((variable_declarator name: [(identifier) @imported (object_pattern [(shorthand_property_identifier_pattern) @imported (pair_pattern value: (identifier) @imported)])] value: (call_expression function: (identifier) @_r)) (#eq? @_r "require"))
(_ [(return_statement) (throw_statement) (continue_statement) (break_statement)] . [(expression_statement) (lexical_declaration) (if_statement) (for_statement) (for_in_statement) (while_statement) (switch_statement) (try_statement) (return_statement) (throw_statement)] @unreachable)
((call_expression function: (member_expression object: (_) @handler.tried property: (_) @_c) arguments: (arguments . (arrow_function body: [(array) (parenthesized_expression) (string) (number)] @handler.body) .)) @handler (#eq? @_c "catch"))
