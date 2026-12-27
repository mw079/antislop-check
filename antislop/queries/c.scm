; null: NULL
; print: f?printf|puts
; raise: abort
; exact: _(STR)?EQ(UAL)?\w*\(
; skipped: \bDISABLED_
; skip: GTEST_SKIP|TEST_IGNORE
; suppress: NOLINT(?:NEXTLINE)?(?!\()\b
; declare: const
; implied: \breturn\b

(comment) @comment
((function_definition declarator: [(function_declarator declarator: (_) @function.name parameters: (_) @function.parameters)
  (_ (function_declarator declarator: (_) @function.name parameters: (_) @function.parameters))] body: (compound_statement) @function.body) @function
  (#not-match? @function.name "^[A-Z][A-Z0-9_]+$"))
((function_definition declarator: (function_declarator declarator: (identifier) @test.name) body: (_) @test.body) @test (#match? @test.name "^test(_|[A-Z])|_test$"))
((expression_statement (call_expression function: (identifier) @_f arguments: (_) @test.name)) @test . (compound_statement) @test.body (#match? @_f "^(\\w+_)?TEST(_\\w+)?$"))
((call_expression function: (_) @_f) @assert (#match? @_f "[aA]ssert|ASSERT|^(expect_|check_|BOOST_\\w+|EXPECT|CHECK|REQUIRE|FAIL|ck_|fail_unless|fail_if)"))
((preproc_call argument: (_) @silenced) (#match? @silenced "diagnostic ignored \"-W(all|extra|everything)\""))
((function_definition declarator: [(function_declarator declarator: (_) @reachable) (_ (function_declarator declarator: (_) @reachable))]) @_d (#not-match? @_d "^static\\b"))
(compound_statement [(return_statement) (break_statement) (continue_statement) (goto_statement)] . [(expression_statement) (declaration) (if_statement) (return_statement)] @unreachable)
