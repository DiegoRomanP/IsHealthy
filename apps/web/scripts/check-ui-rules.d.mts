export interface UiRuleViolation {
  rule: string;
  file: string;
  line: number;
  message: string;
}

export function runUiRules(webRoot: string): UiRuleViolation[];
