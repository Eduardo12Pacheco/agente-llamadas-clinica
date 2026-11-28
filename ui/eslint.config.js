import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

const literalRule = {
  selector: "JSXText[value=/[A-Za-zÁÉÍÓÚáéíóúñÑ]{2,}/]",
  message: "Use the i18n dictionary instead of literal JSX text.",
};
const attributeRule = {
  selector:
    "JSXAttribute[name.name=/^(aria-label|title|placeholder|alt)$/] > Literal[value=/[A-Za-zÁÉÍÓÚáéíóúñÑ]{2,}/]",
  message: "Use the i18n dictionary for accessible labels and placeholders.",
};

export default tseslint.config(
  { ignores: ["dist", "coverage", "../src/clinic_voice_agent/web/static", "e2e", "playwright-report", "test-results", "eslint.config.js", "vite.config.ts", "vitest.setup.ts", "playwright.config.ts", "scripts/**", "public/**"] },
  js.configs.recommended,
  ...tseslint.configs.recommendedTypeChecked,
  {
    files: ["src/**/*.{ts,tsx}"],
    languageOptions: {
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
    plugins: { "react-hooks": reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "no-restricted-syntax": ["error", literalRule, attributeRule],
      "@typescript-eslint/no-misused-promises": ["error", { checksVoidReturn: false }],
    },
  },
  {
    files: ["src/**/*.test.{ts,tsx}"],
    rules: {
      "no-restricted-syntax": "off",
      "@typescript-eslint/no-unsafe-assignment": "off",
      "@typescript-eslint/no-unsafe-member-access": "off",
      "@typescript-eslint/no-unsafe-call": "off",
      "@typescript-eslint/no-unsafe-argument": "off",
    },
  },
);
