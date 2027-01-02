import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import Journey, { type Studio } from "../../src/components/journey";

const studio: Studio = {
  title: "Synthetic salon", branch: "Branch", pack: "salon", next_contact: "Ask staff",
  offers: [{ slug: "haircut", name: "Haircut", revision_id: "r1", form_revision: "f1",
    price_minor: 45000, duration_minutes: 45, variants: [], modifiers: [] }],
};
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
test("filter reset and explicitly non-persistent preview", () => {
  render(<Journey studio={studio} site="preview-salon"/>);
  fireEvent.change(screen.getByLabelText("Search"), { target: { value: "missing" } });
  expect(screen.getByText(/No services match/)).toBeInTheDocument();
  fireEvent.click(screen.getByText("Reset filters"));
  fireEvent.click(screen.getByText("Choose"));
  expect(screen.getByLabelText("Email for the reply")).toBeRequired();
  expect(screen.getByLabelText(/Optional: receive marketing/)).not.toBeChecked();
  fireEvent.change(screen.getByLabelText("Email for the reply"), { target: { value: "demo@example.com" } });
  fireEvent.click(screen.getByText("Request service"));
  expect(screen.getByText("Reference: DEMO-PREVIEW")).toBeInTheDocument();
});
test("pending prevents duplicate submit; retry preserves idempotency key", async () => {
  let fail!: (value: Response) => void;
  const fetchMock = vi.fn().mockImplementationOnce(() => new Promise<Response>(resolve => { fail = resolve; }))
    .mockResolvedValueOnce(Response.json({ reference: "SYNTHETIC", status: "requested" }));
  vi.stubGlobal("fetch", fetchMock);
  render(<Journey studio={studio} site="studio-test" live/>);
  fireEvent.click(screen.getByText("Choose"));
  fireEvent.change(screen.getByLabelText("Email for the reply"), { target: { value: "demo@example.com" } });
  fireEvent.click(screen.getByText("Request service"));
  expect(screen.getByText("Sending…")).toBeDisabled();
  expect(fetchMock).toHaveBeenCalledTimes(1);
  fail(new Response(null, { status: 503 }));
  await screen.findByRole("alert");
  fireEvent.click(screen.getByText("Retry request"));
  await waitFor(() => expect(screen.getByText("Reference: SYNTHETIC")).toBeInTheDocument());
  expect(fetchMock.mock.calls[0][1].headers["Idempotency-Key"]).toBe(fetchMock.mock.calls[1][1].headers["Idempotency-Key"]);
});
