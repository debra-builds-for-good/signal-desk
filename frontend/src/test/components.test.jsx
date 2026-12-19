import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import ConfidenceMeter from "../components/ConfidenceMeter.jsx";
import QueueItem from "../components/QueueItem.jsx";
import ReviewPanel from "../components/ReviewPanel.jsx";

const decision = {
  group_id: "GRP-004", alert_ids: ["ALR-1001", "ALR-1003"], severity: "high",
  disposition: "escalate", confidence: 0.85, summary: "PowerShell on FIN-LT-042",
  rationale: [], evidence: [], recommended_actions: [], needs_human_review: true,
  guardrail_notes: [], triaged_by: "offline-rules", review: null,
};

describe("ConfidenceMeter", () => {
  it("explains a value below the auto-close line", () => {
    render(<ConfidenceMeter value={0.5} threshold={0.85} />);
    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "50");
    expect(screen.getByText(/an analyst checks it/)).toBeInTheDocument();
  });
});

describe("QueueItem", () => {
  it("shows status and selects on click", () => {
    const onSelect = vi.fn();
    render(<ul><QueueItem decision={decision} selected={false} onSelect={onSelect} /></ul>);
    expect(screen.getByText("Needs review")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button"));
    expect(onSelect).toHaveBeenCalledWith("GRP-004");
  });

  it("shows the analyst's override, not the agent's call", () => {
    const reviewed = { ...decision, review: { action: "override", disposition: "false_positive", severity: "low" } };
    render(<ul><QueueItem decision={reviewed} selected onSelect={() => {}} /></ul>);
    expect(screen.getByText("Overridden")).toBeInTheDocument();
    expect(screen.getByText("False positive")).toBeInTheDocument();
  });
});

describe("ReviewPanel", () => {
  it("sends an accept", async () => {
    const onReview = vi.fn().mockResolvedValue({});
    render(<ReviewPanel decision={decision} onReview={onReview} />);
    fireEvent.change(screen.getByPlaceholderText("Your name"), { target: { value: "sam" } });
    fireEvent.click(screen.getByText("Accept decision"));
    await waitFor(() => expect(onReview).toHaveBeenCalledWith("GRP-004", expect.objectContaining({ action: "accept", analyst: "sam" })));
  });

  it("blocks an override that changes nothing", () => {
    render(<ReviewPanel decision={decision} onReview={vi.fn()} />);
    fireEvent.click(screen.getByText("Override"));
    expect(screen.getByText("Save override")).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Disposition"), { target: { value: "false_positive" } });
    expect(screen.getByText("Save override")).toBeEnabled();
  });
});
