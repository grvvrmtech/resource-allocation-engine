async function call(path, body, signal) {
  let response;
  try {
    response = await fetch(`/api/${path}`, body === undefined ? { signal } : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal,
    });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error("Cannot reach the planning service. Check that the backend is running on port 8000.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(data?.detail ?? `The planning service returned an error (${response.status}). Check its log.`);
  }
  return data;
}

export const getOptions = () => call("options");
export const getInstance = (body, signal) => call("instance", body, signal);
export const applyWhatIf = (instance, change) => call("whatif", { instance, change });
export const solve = (instance, strategies, signal) =>
  call("solve", { instance, strategies, time_limit_s: 30 }, signal);
