import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LessonContent } from "@/components/GenUILessonContent";

describe("LessonContent", () => {
  it("preserves the paragraphs and limited bold and emphasis formatting", () => {
    const { container } = render(<LessonContent content={"First **important** paragraph.\n\nThen *another*."} />);
    expect(container.querySelectorAll("p")).toHaveLength(2);
    expect(screen.getByText("important").tagName).toBe("STRONG");
    expect(screen.getByText("another").tagName).toBe("EM");
  });

  it("renders authored HTML as text, never an active element", () => {
    const { container } = render(<LessonContent content={'<img src=x onerror="alert(1)">'} />);
    expect(screen.getByText('<img src=x onerror="alert(1)">')).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
  });
});
