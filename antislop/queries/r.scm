; null: NULL|NA
; empty: TRUE|FALSE
; noop: next
; print: message|cat|print
; raise: stop|(rlang::)?abort
; exact: \bexpect_identical\(
; mock: _mocked_bindings\(|\bwith_mock\(
; suppress: nolint(?! *:)\b
; debug: browser\(\)
; assigns: binary_operator

(comment) @comment
(binary_operator lhs: (identifier) @function.name rhs: (function_definition body: (_) @function.body)) @function
((call function: (identifier) @_f arguments: (arguments . (argument value: (string) @scope.name) (argument value: (braced_expression) @scope.body))) @scope (#eq? @_f "describe"))
((call function: (identifier) @_f arguments: (arguments . (argument value: (string) @test.name) (argument value: (braced_expression) @test.body))) @test (#any-of? @_f "test_that" "it"))
((call function: (_) @_f) @assert (#match? @_f "^(testthat::)?expect(_|$)|^stopifnot$"))
((call function: (_) @_f arguments: (arguments . (argument value: (_) @handler.tried) (argument name: (_) @_n value: (function_definition body: (_) @handler.body)) @handler)) (#match? @_f "(tryCatch|try_fetch)$") (#eq? @_n "error"))
((_ (call function: (identifier) @_f arguments: (arguments . (argument value: (_) @handler.tried) (argument name: (_) @_n value: (true)))) @handler . (call)) (#eq? @_f "try") (#eq? @_n "silent"))
((call function: (identifier) @_f arguments: (arguments . (argument value: [(identifier) @import (string (string_content) @import)]) .)) (#any-of? @_f "library" "require" "requireNamespace"))
(namespace_operator lhs: (identifier) @import)
((binary_operator lhs: (identifier) @reachable rhs: (function_definition)) (#match? @reachable "\\."))
([(braced_expression [(call function: (return)) (break) (next)] . (_) @unreachable) (braced_expression (call function: (identifier) @_r) . (_) @unreachable)] (#eq? @_r "stop"))
