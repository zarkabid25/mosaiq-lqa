import Papa from "papaparse"
import * as XLSX from "xlsx"
import { getUniqueStrings } from "@/lib/tabular-file"

export function readHeaders(file: File): Promise<string[]> {
  return new Promise((resolve, reject) => {
    const ext = file.name.toLowerCase();
    const reader = new FileReader();

    if (ext.endsWith(".csv") || ext.endsWith(".tsv")) {
      reader.onload = (e) => {
        const text = e.target?.result as string;
        const delimiter = ext.endsWith(".tsv") ? "\t" : ",";
        Papa.parse(text, {
          delimiter,
          preview: 1,
          complete: (results: any) => {
            resolve(getUniqueStrings((results.data[0] as string[]) || []));
          },
          error: (err: any) => reject(err),
        });
      };
      reader.readAsText(file);
    } else if (ext.endsWith(".xlsx")) {
      reader.onload = (e) => {
        const data = new Uint8Array(e.target?.result as ArrayBuffer);
        const workbook = XLSX.read(data, { type: "array" });
        const firstSheet = workbook.Sheets[workbook.SheetNames[0]];
        const headers = XLSX.utils.sheet_to_json(firstSheet, { header: 1 })[0] as string[];
        resolve(getUniqueStrings(headers || []));
      };
      reader.readAsArrayBuffer(file);
    } else {
      resolve([]); // Not a tabular file
    }
  });
}
