// Reads an Indian Corporate Identity Number (CIN), e.g. U72200KA2013PTC097389:
// listed or unlisted, industry code, state of registration, year of
// incorporation, kind of company, registration number. Mirrors
// fetchers/intel/sitefacts.py's decode_cin.

const STATES: Record<string, string> = {
  AN: "Andaman and Nicobar Islands", AP: "Andhra Pradesh", AR: "Arunachal Pradesh", AS: "Assam", BR: "Bihar",
  CH: "Chandigarh", CT: "Chhattisgarh", CG: "Chhattisgarh", DD: "Daman and Diu", DL: "Delhi",
  DN: "Dadra and Nagar Haveli", GA: "Goa", GJ: "Gujarat", HP: "Himachal Pradesh", HR: "Haryana", JH: "Jharkhand",
  JK: "Jammu and Kashmir", KA: "Karnataka", KL: "Kerala", LA: "Ladakh", LD: "Lakshadweep", MH: "Maharashtra",
  ML: "Meghalaya", MN: "Manipur", MP: "Madhya Pradesh", MZ: "Mizoram", NL: "Nagaland", OR: "Odisha", OD: "Odisha",
  PB: "Punjab", PY: "Puducherry", RJ: "Rajasthan", SK: "Sikkim", TG: "Telangana", TS: "Telangana", TN: "Tamil Nadu",
  TR: "Tripura", UP: "Uttar Pradesh", UR: "Uttarakhand", UK: "Uttarakhand", WB: "West Bengal",
};
const KINDS: Record<string, string> = {
  PTC: "Private limited company", PLC: "Public limited company", OPC: "One-person company",
  FTC: "Private subsidiary of a foreign company", FLC: "Public subsidiary of a foreign company",
  NPL: "Not-for-profit (Section 8) company", GOI: "Central government company", SGC: "State government company",
  GAP: "Private company limited by guarantee", GAT: "Public company limited by guarantee",
  ULL: "Unlimited public company", ULT: "Unlimited private company",
};

export type Cin = { cin: string; listed: boolean; state: string; year: number; kind: string };

export function decodeCin(cin: string): Cin | null {
  const m = /^([LU])(\d{5})([A-Z]{2})(\d{4})([A-Z]{3})(\d{6})$/.exec(cin.trim().toUpperCase());
  if (!m || !STATES[m[3]] || !KINDS[m[5]]) return null;
  return { cin: m[0], listed: m[1] === "L", state: STATES[m[3]], year: Number(m[4]), kind: KINDS[m[5]] };
}
