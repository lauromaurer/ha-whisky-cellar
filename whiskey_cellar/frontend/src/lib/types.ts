// The whiskey types in display order. Own file without Svelte, so plain-logic
// modules (and their Node tests) can use it.
import type { WhiskeyType } from "./api";

export const WHISKEY_TYPES: WhiskeyType[] = ["single_malt", "blended_malt", "blend", "bourbon", "rye", "other"];
