# Guidance for AI Coding Agents

- Do not introduce server-side persistence or external cloud dependencies.
- Keep code, types, function names, comments, and default UI and error messages in English; provide German text only through translation files. Do not use TypeScript `any`.
- Write custom message text for all `console` output in English; localized UI error messages remain unchanged.
- Documentation: Every named function and component must have a JSDoc comment with a brief description of its purpose. This also applies to named arrow functions. Add missing comments when modifying existing code.
- Extract larger components into separate files.
- Always run tests, lint, type checks, and builds directly in the project directory.
- Do not create a project copy or a separate workspace for tests.

## Documentation
- Store documentation under `docs/`.
- Keep interface documentation under `docs/interfaces` up to date.
- Document findings from tests in the interface documentation.
- Store flow diagrams as `*.puml` files.

