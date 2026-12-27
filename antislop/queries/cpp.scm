; null: nullptr|std::nullopt
; print: (std::)?(cerr|cout) *<<
; mock: \b(ON|EXPECT)_CALL\(
; declare: auto|using
; vague: std::exception

[(class_specifier name: (_) @scope.name body: (_) @scope.body) (struct_specifier name: (_) @scope.name body: (_) @scope.body)] @scope
((function_definition declarator: (function_declarator declarator: (identifier) @_f parameters: (_) @test.name) body: (_) @test.body) @test (#match? @_f "^(\\w+_)?TEST(_\\w+)?$"))
((try_statement body: (_) @handler.tried (catch_clause parameters: (_) @_p body: (_) @handler.body) @handler) (#match? @_p "^\\((\\.\\.\\.|(const )?(std::)?exception\\b.*)\\)$"))
(field_declaration_list (function_definition declarator: [(function_declarator declarator: (_) @reachable) (_ (function_declarator declarator: (_) @reachable))]))
(compound_statement (throw_statement) . [(expression_statement) (declaration) (if_statement) (return_statement)] @unreachable)
