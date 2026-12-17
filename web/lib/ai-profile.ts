/** "gemini-2.5-flash", and whether a visitor's own key ran it, from an extraction method or model name. */
export function describeModel(method: string): { model: string; visitor: boolean } {
  const m = method.replace(/\+headline$/, "");
  return { model: m.replace(/^llm:/, "").replace(/:visitor-key$/, ""), visitor: m.endsWith(":visitor-key") };
}
