import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import GenUIRenderer from "@/components/GenUIRenderer";
import type { LessonBlockResponse } from "@/lib/brain-client";

function block(componentType: string, title: string): LessonBlockResponse {
  return {
    block_id: "fixed-block-id",
    block_type: "GENUI_ASSEMBLY",
    content: "",
    genui_assembly_data: {
      component_type: componentType,
      props: { title, sections: [{ heading: "Main idea", content: "The first section" }] },
    },
  };
}

describe("GENUI_ASSEMBLY registry changes", () => {
  it("updates props and safely transitions between registered and unknown renderers", () => {
    const view = (componentType: string, title: string) => (
      <GenUIRenderer lessonId="lesson-fixture" isHomestead={false} blocks={[block(componentType, title)]} />
    );
    const { rerender } = render(view("TextExplanation", "First title"));
    expect(screen.getByText("First title")).toBeInTheDocument();
    rerender(view("TextExplanation", "Updated title"));
    expect(screen.getByText("Updated title")).toBeInTheDocument();
    rerender(view("Unregistered", "Not rendered"));
    expect(screen.getByText("Unknown component: Unregistered")).toBeInTheDocument();
    rerender(view("TextExplanation", "Restored title"));
    expect(screen.getByText("Restored title")).toBeInTheDocument();
  });
});
