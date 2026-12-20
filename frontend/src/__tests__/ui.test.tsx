import { act, cleanup, render, renderHook, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api";
import { CountTile, useAsync, useCountUp, useDebounced } from "../ui";

afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); });

const deferred = <T,>() => { let resolve!: (v: T) => void; const promise = new Promise<T>((r) => { resolve = r; }); return { promise, resolve }; };

describe("useAsync", () => {
  it("ignores a slow response that arrives after a newer request (no stale results)", async () => {
    const slow = deferred<string>(); const fast = deferred<string>();
    const { result, rerender } = renderHook(({ k }) => useAsync(() => (k === "a" ? slow.promise : fast.promise), [k]), { initialProps: { k: "a" } });
    rerender({ k: "b" });
    await act(async () => { fast.resolve("B"); });
    await waitFor(() => expect(result.current.data).toBe("B"));
    await act(async () => { slow.resolve("A"); });           // late, out-of-order
    expect(result.current.data).toBe("B");
  });

  it("surfaces errors and clears loading", async () => {
    const { result } = renderHook(() => useAsync(() => Promise.reject(new Error("boom")), []));
    await waitFor(() => expect(result.current.error).toBe("boom"));
    expect(result.current.loading).toBe(false);
  });
});

describe("useDebounced", () => {
  it("only emits the last value after the pause", () => {
    vi.useFakeTimers();
    const { result, rerender } = renderHook(({ v }) => useDebounced(v, 300), { initialProps: { v: "" } });
    rerender({ v: "o" }); rerender({ v: "or" }); rerender({ v: "ord" });
    expect(result.current).toBe("");
    act(() => { vi.advanceTimersByTime(299); });
    expect(result.current).toBe("");
    act(() => { vi.advanceTimersByTime(2); });
    expect(result.current).toBe("ord");
  });
});

describe("count-up", () => {
  beforeEach(() => {
    window.matchMedia = ((q: string) => ({ matches: q.includes("reduce"), addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia;
  });
  it("jumps straight to the value when the user prefers reduced motion", () => {
    const { result } = renderHook(() => useCountUp(42));
    expect(result.current).toBe(42);
  });
  it("tile exposes the final value to assistive tech and hides the animated digits", () => {
    render(<MemoryRouter><CountTile value={7} label="Open" to="/incidents" /></MemoryRouter>);
    const link = screen.getByRole("link", { name: /^Open\s*:\s*7$/ });
    expect(link.getAttribute("href")).toBe("/incidents");
    expect(link.querySelector(".n")?.getAttribute("aria-hidden")).toBe("true");
  });
  it("tile without data says so instead of reading a placeholder dash", () => {
    render(<MemoryRouter><CountTile value={null} label="Mean hours" /></MemoryRouter>);
    expect(screen.getByText(/: no data/)).toBeTruthy(); expect(screen.queryByText("—", { selector: "[aria-hidden]" })).toBeTruthy();
  });
});

describe("api errors", () => {
  it("turns FastAPI validation arrays into readable text", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ detail: [{ loc: ["body", "title"], msg: "String should have at least 3 characters" }] }), { status: 422 }));
    await expect(api.create({})).rejects.toThrow("title: String should have at least 3 characters");
  });
  it("reports an unreachable backend plainly", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("failed"));
    await expect(api.overview()).rejects.toThrow(/Cannot reach the IncidentIQ API/);
  });
  it("asks for a forced re-run only when requested", async () => {
    const f = vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response("{}", { status: 201 }));
    await api.investigate("x"); await api.investigate("x", true);
    expect(String(f.mock.calls[0][0])).not.toContain("force");
    expect(String(f.mock.calls[1][0])).toContain("force=true");
  });
});
