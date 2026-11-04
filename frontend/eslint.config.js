import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import globals from "globals";
import tseslint from "typescript-eslint";

/** ADR-0012: the only inline style allowed is passing CSS custom properties (`style={{ "--x": value }}`). */
const ssccPlugin = {
  rules: {
    "no-inline-style": {
      meta: {
        type: "suggestion",
        docs: { description: "Styling belongs in tokens.css / components.css / pages.css (ADR-0012)." },
        schema: [],
      },
      create(context) {
        return {
          JSXAttribute(node) {
            if (node.name.type !== "JSXIdentifier" || node.name.name !== "style") return;
            const value = node.value;
            const expr = value && value.type === "JSXExpressionContainer" ? value.expression : null;
            if (expr && expr.type === "ObjectExpression") {
              const onlyCustomProps = expr.properties.every(
                (p) =>
                  p.type === "Property" &&
                  !p.computed &&
                  p.key.type === "Literal" &&
                  typeof p.key.value === "string" &&
                  p.key.value.startsWith("--"),
              );
              if (onlyCustomProps && expr.properties.length > 0) return;
            }
            context.report({
              node,
              message: "Inline style is not allowed; add a class in components.css / pages.css (ADR-0012).",
            });
          },
        };
      },
    },
  },
};

export default tseslint.config(
  { ignores: ["dist", "coverage", "node_modules", ".vite"] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    files: ["**/*.{ts,tsx}"],
    languageOptions: {
      ecmaVersion: 2022,
      globals: globals.browser,
    },
    plugins: {
      "react-hooks": reactHooks,
      "react-refresh": reactRefresh,
      sscc: ssccPlugin,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "react-refresh/only-export-components": ["warn", { allowConstantExport: true }],
      "no-restricted-syntax": [
        "error",
        {
          selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
          message: "Scanner output is untrusted; never inject HTML.",
        },
      ],
      // "warn" until the backlog in docs/design/design-system.md §11 is cleared, then "error".
      "sscc/no-inline-style": "warn",
      "@typescript-eslint/no-unused-vars": ["error", { argsIgnorePattern: "^_" }],
    },
  },
);
