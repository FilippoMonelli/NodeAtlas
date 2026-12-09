// Globals of the server pages, for the type checker (npm run typecheck); nothing here runs.

interface Window {
  /** page.js: helpers shared by the classic scripts of the server pages. */
  nodeatlasPage: {
    post(form: HTMLFormElement, fields?: Record<string, string>): Promise<void>;
    autoClose(details: HTMLDetailsElement, onEscape?: () => void): void;
  };
  /** main.js: the editor's objects, handy in the browser console while developing. */
  nodeatlas?: object;
}
