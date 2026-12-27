; anything: : *any\b
((as_expression (predefined_type) @_any) @silenced (#eq? @_any "any"))
(class_body (decorator) . (comment)* . (method_definition name: (_) @reachable))
(import_require_clause (identifier) @imported)
