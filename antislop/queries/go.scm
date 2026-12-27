; debug: fmt\.Printf\("%[+#]v(\\n)?", .*\)|spew\.Dump\(.*\)
; null: nil
; print: fmt\.Print\w*|log\.Print\w*|println
; raise: panic
; mock: \bgomock\.|\bNewMock\w*\(|\b[mM]ock\w*\{
; skips_all: //go:build ignore\b
; skip: t\.Skip(Now|f)?
; slow: testing\.Short\(\)
; suppress: nolint(?! *:)\b
; plumbing: \berr(or)? != nil|\bNoError\(|NotNil\(
; wrap: func f()
; declare: var|const|func
; implied: \n\s*(?!assert\b|require\b)\w+\.\w+\(t\b
; wraps: return\b.*\b(errors\.New|fmt\.Errorf)
; anything: \b(any|interface\{\})(?=[\s,)])

(comment) @comment
(function_declaration name: (identifier) @function.name body: (block) @function.body) @function
(method_declaration name: (field_identifier) @function.name body: (block) @function.body) @function
((function_declaration name: (identifier) @test.name body: (block) @test.body) @test (#match? @test.name "^(Test|Fuzz)") (#not-eq? @test.name "TestMain"))
((method_declaration receiver: (_) @_r name: (_) @test.name parameters: (_) @_p body: (_) @test.body) @test (#match? @_r "[sS]uite") (#match? @test.name "^Test") (#eq? @_p "()"))
((call_expression function: (selector_expression operand: (_) @_o)) @assert (#match? @_o "^(assert|require)$|^\\w+\\.(Require|Assert)\\(\\)$"))
((call_expression function: (selector_expression operand: (identifier) @_o field: (_) @_f)) @assert (#match? @_o "^(s|ts|suite)$") (#match? @_f "^(Not)?(Equal|True|False|Nil|Error|NoError|Contains|Empty|Len|Zero|Panics|ElementsMatch|JSONEq)"))
((call_expression function: (selector_expression operand: (identifier) @_o field: (field_identifier) @_f)) @assert (#eq? @_o "t") (#match? @_f "^(Error|Fatal|Fail)"))
((call_expression function: (identifier) @_f) @assert (#match? @_f "^(assert|require|expect|check|verify)[A-Z]"))
((if_statement consequence: (block (statement_list (expression_statement (call_expression function: (selector_expression operand: (identifier) @_o field: (field_identifier) @_f)))))) @assert (#eq? @_o "t") (#match? @_f "^(Error|Fatal|Fail)"))
((if_statement condition: (binary_expression) @_c consequence: (block) @handler.body) @handler (#match? @_c "^\\w*[eE]rr != nil$") (#not-match? @handler.body "^\\{\\s*return\\s*\\}$"))
(import_spec path: (interpreted_string_literal) @import)
([(function_declaration name: (_) @reachable) (method_declaration name: (_) @reachable)] (#match? @reachable "^([A-Z]|(main|init)$)"))
(statement_list [(return_statement) (break_statement) (continue_statement)] . [(expression_statement) (assignment_statement) (short_var_declaration) (if_statement) (for_statement) (return_statement)] @unreachable)
