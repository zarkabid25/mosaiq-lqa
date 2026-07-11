import type { Framework } from "@/types/quality";

// Props for NewFrameworkModal component
export type Props = {
  isOpen: boolean;
  onClose: () => void;
  frameworks: Framework[];
  onSave?: (fw: Framework) => void;
  /**
   * clientId is required for create requests so the modal can call the
   * backend create endpoint. Pass the same client id used by the page.
   */
  clientId?: number | string;
  initial?: Framework | null;
};
