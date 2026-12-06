import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StatusBadge, SeverityBadge, OutcomeBadge } from "@/components/ui/badges";
import { Tabs } from "@/components/ui/Tabs";
import { Modal } from "@/components/ui/Modal";

describe("status rendering", () => {
  it("shows text and an icon, not only colour", () => {
    const { container } = render(
      <>
        <StatusBadge status="violation" />
        <SeverityBadge severity="critical" />
        <OutcomeBadge outcome="evaluation_error" />
      </>,
    );
    expect(screen.getByText("Violation")).toBeInTheDocument();
    expect(screen.getByText("Critical")).toBeInTheDocument();
    expect(screen.getByText("Evaluation error")).toBeInTheDocument();
    expect(container.querySelectorAll("svg").length).toBe(3);
  });

  it("renders a dash for no severity", () => {
    render(<SeverityBadge severity={null} />);
    expect(screen.getByLabelText("No severity")).toBeInTheDocument();
  });
});

describe("tabs and modal keyboard behaviour", () => {
  it("moves between tabs with arrow keys", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Tabs label="t" tabs={[{ id: "a", label: "A" }, { id: "b", label: "B" }]} value="a" onChange={onChange} />);
    screen.getByRole("tab", { name: "A" }).focus();
    await user.keyboard("{ArrowRight}");
    expect(onChange).toHaveBeenCalledWith("b");
  });

  it("closes the modal on Escape", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(<Modal open onClose={onClose} title="Test"><button>inside</button></Modal>);
    expect(screen.getByRole("dialog", { name: "Test" })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalled();
  });
});
