import banking77Raw from "../../datasets/samples/banking77.jsonl?raw";
import bitextSupportRaw from "../../datasets/samples/bitext_support.jsonl?raw";
import commitmentsGoldRaw from "../../datasets/gold/commitments_gold.csv?raw";

export type BankingExample = {
  text: string;
  label: number;
  intent: string;
};

export type BitextExample = {
  instruction: string;
  intent: string;
  category: string;
  response: string;
};

export type BlenderExample = {
  query: string;
  neg: string[];
  pos: string[];
};

export type CommitmentExample = {
  id: string;
  text: string;
  owners: string;
  duePhrases: string;
  notes: string;
};

function parseJsonLines(raw: string) {
  return raw
    .split(/\r?\n/)
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line) as Record<string, unknown>);
}

const bankingIntentNames: Record<number, string> = {
  11: "card_delivery_estimate",
  13: "card_not_working",
  32: "exchange_via_app",
};

export const bankingExamples: BankingExample[] = parseJsonLines(banking77Raw).map((row) => {
  const label = Number(row["label"]);
  return {
    text: String(row["text"] ?? ""),
    label,
    intent: bankingIntentNames[label] ?? `intent_${label}`,
  };
});

export const bitextExamples: BitextExample[] = parseJsonLines(bitextSupportRaw).map((row) => ({
  instruction: String(row["instruction"] ?? ""),
  intent: String(row["intent"] ?? ""),
  category: String(row["category"] ?? ""),
  response: String(row["response"] ?? ""),
}));

function parseCsv(raw: string) {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let quoted = false;

  for (let i = 0; i < raw.length; i++) {
    const char = raw[i];
    const next = raw[i + 1];
    if (char === '"' && quoted && next === '"') {
      field += '"';
      i++;
    } else if (char === '"') {
      quoted = !quoted;
    } else if (char === "," && !quoted) {
      row.push(field);
      field = "";
    } else if ((char === "\n" || char === "\r") && !quoted) {
      if (char === "\r" && next === "\n") i++;
      row.push(field);
      if (row.some((value) => value.trim())) rows.push(row);
      row = [];
      field = "";
    } else {
      field += char;
    }
  }
  row.push(field);
  if (row.some((value) => value.trim())) rows.push(row);
  return rows;
}

const [commitmentHeader, ...commitmentRows] = parseCsv(commitmentsGoldRaw);
const commitmentColumns = new Map(commitmentHeader?.map((name, index) => [name, index]));

export const commitmentExamples: CommitmentExample[] = commitmentRows.map((row) => {
  const column = (name: string) => row[commitmentColumns.get(name) ?? -1] ?? "";
  return {
    id: column("id"),
    text: column("text"),
    owners: column("owners"),
    duePhrases: column("due_phrases"),
    notes: column("notes"),
  };
});
