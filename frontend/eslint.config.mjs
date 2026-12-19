import { dirname } from "path";
import { fileURLToPath } from "url";
import { FlatCompat } from "@eslint/eslintrc";

const compat = new FlatCompat({ baseDirectory: dirname(fileURLToPath(import.meta.url)) });

const config = [
  { ignores: ["next-env.d.ts", ".next/**", "node_modules/**", "src/lib/api/generated.ts", "playwright-report/**"] },
  ...compat.extends("next/core-web-vitals", "next/typescript"),
  {
    rules: {
      // Pages compose views; they must not reach the network directly.
      "no-restricted-globals": ["error", { name: "fetch", message: "Use lib/api/client.ts" }],
    },
  },
  { files: ["src/lib/api/client.ts", "src/test/**", "e2e/**"], rules: { "no-restricted-globals": "off" } },
];

export default config;
