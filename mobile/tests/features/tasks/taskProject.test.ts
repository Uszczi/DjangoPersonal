import { describe, expect, it } from "vitest";

import type { ProjectResponse } from "@personal/shared/generated/api";

import { selectedTaskProject } from "@/features/tasks/taskProject";

function project(id: string, isInbox = false): ProjectResponse {
  return { id, name: id, isInbox } as unknown as ProjectResponse;
}

const inbox = project("inbox", true);
const garden = project("garden");

describe("selectedTaskProject", () => {
  it("is the remembered Project while the user has it", () => {
    expect(selectedTaskProject([inbox, garden], "garden")).toBe(garden);
  });

  it("falls back to the Inbox when the remembered Project is gone", () => {
    expect(selectedTaskProject([garden, inbox], "deleted")).toBe(inbox);
    expect(selectedTaskProject([garden, inbox], null)).toBe(inbox);
  });

  it("is null with no Projects", () => {
    expect(selectedTaskProject([], "garden")).toBeNull();
  });
});
