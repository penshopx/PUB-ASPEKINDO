import corpus from "../data/lpjk-knowledge.json";

export const KNOWLEDGE_SPECIALISTS = {
  simpan_tenaga_kerja: {
    label: "SIMPAN Tenaga Kerja",
    instructions:
      "Fokus pada pencatatan tenaga kerja konstruksi, akun TKK, SKK, pengalaman, dan dokumen pendukung. Jangan menerapkan prosedur BUJK kecuali pertanyaan atau kutipan memang mencakupnya.",
  },
  simpan_badan_usaha: {
    label: "SIMPAN Badan Usaha",
    instructions:
      "Fokus pada data dan pengalaman BUJK, asosiasi, proses mainkon/subkon, dan dokumen badan usaha. Jangan menganggap panduan aplikasi sebagai aturan normatif.",
  },
  regulasi_integrasi: {
    label: "Regulasi & Integrasi",
    instructions:
      "Fokus pada dasar aturan, hubungan antarsumber, proses integrasi sistem, dan batas kemutakhiran. Bedakan peraturan, keputusan, paparan, dan panduan; jangan simpulkan hierarki atau pencabutan tanpa kutipan pendukung.",
  },
} as const;

export type KnowledgeSpecialistId = keyof typeof KNOWLEDGE_SPECIALISTS;

export type KnowledgeSpecialistRoute = {
  ids: KnowledgeSpecialistId[];
  label: string | null;
  systemContext: string;
};

const themeById = new Map<string, string>(
  corpus.documents.map((doc) => {
    const theme = (doc as typeof doc & { theme?: unknown }).theme;
    return [doc.id, typeof theme === "string" ? theme : ""] as const;
  }),
);

function specialistSignals(query: string): Set<KnowledgeSpecialistId> {
  const text = query.toLowerCase().normalize("NFKC");
  const selected = new Set<KnowledgeSpecialistId>();
  if (/\b(?:tkk|skk|tenaga kerja(?: konstruksi)?|tenaga ahli|personel konstruksi|pengalaman tenaga kerja)\b/u.test(text)) {
    selected.add("simpan_tenaga_kerja");
  }
  if (/\b(?:bujk|sbu|badan usaha|mainkon|subkon|asosiasi|kualifikasi usaha|legalitas usaha)\b/u.test(text)) {
    selected.add("simpan_badan_usaha");
  }
  if (/\b(?:uu|undang[- ]undang|pp\s*\d|peraturan|regulasi|perm(?:en|en pu|en pupr)|perpres|keputusan|pasal|sijk|integrasi|dasar hukum|ketentuan)\b/u.test(text)) {
    selected.add("regulasi_integrasi");
  }
  return selected;
}

export function routeKnowledgeSpecialists(
  query: string,
  sources: readonly { id: string }[],
): KnowledgeSpecialistRoute {
  const byQuestion = specialistSignals(query);
  const selected = new Set(byQuestion);
  let hasCrossThemeSource = false;

  if (!byQuestion.size) {
    for (const source of sources) {
      const theme = themeById.get(source.id);
      if (theme === "SIMPAN Tenaga Kerja") selected.add("simpan_tenaga_kerja");
      if (theme === "SIMPAN Badan Usaha") selected.add("simpan_badan_usaha");
      if (theme === "Regulasi dan Integrasi" || theme === "Layanan Sertifikasi") {
        selected.add("regulasi_integrasi");
      }
      if (theme === "SIMPAN Lintas Tema") hasCrossThemeSource = true;
    }
  }

  if (hasCrossThemeSource) {
    selected.add("simpan_tenaga_kerja");
    selected.add("simpan_badan_usaha");
  }

  const ids = (Object.keys(KNOWLEDGE_SPECIALISTS) as KnowledgeSpecialistId[])
    .filter((id) => selected.has(id));
  if (!ids.length) return { ids, label: null, systemContext: "" };

  const label = ids.map((id) => KNOWLEDGE_SPECIALISTS[id].label).join(" + ");
  const assignments = ids.map((id) => `- ${KNOWLEDGE_SPECIALISTS[id].label}: ${KNOWLEDGE_SPECIALISTS[id].instructions}`).join("\n");
  return {
    ids,
    label,
    systemContext: `\nPENGARAH PAKAR CERDAS — RUTE SPESIALIS YANG DITENTUKAN SERVER:\n${assignments}\nGunakan ini sebagai fokus analisis saja, bukan kewenangan atau bukti. Semua spesialis memakai kutipan knowledge base anggota yang sama; jika bukti tidak cukup, nyatakan keterbatasannya. Jawaban tetap satu respons model, tanpa alat atau tindakan otomatis.\n`,
  };
}
