import {
  Document,
  Page,
  View,
  Text,
  Image,
  Font,
  Svg,
  Path,
  StyleSheet,
} from "@react-pdf/renderer"
import type { ProviderGroup } from "./pricing-sidebar"
import { formatModelName, formatCost } from "./pricing-sidebar"

// ── Register Inter font ─────────────────────────────────────────

Font.register({
  family: "Inter",
  fonts: [
    {
      src: "https://fonts.gstatic.com/s/inter/v18/UcCO3FwrK3iLTeHuS_nVMrMxCp50SjIw2boKoduKmMEVuLyfAZ9hjQ.ttf",
      fontWeight: 400,
    },
    {
      src: "https://fonts.gstatic.com/s/inter/v18/UcCO3FwrK3iLTeHuS_nVMrMxCp50SjIw2boKoduKmMEVuI6fAZ9hjQ.ttf",
      fontWeight: 500,
    },
    {
      src: "https://fonts.gstatic.com/s/inter/v18/UcCO3FwrK3iLTeHuS_nVMrMxCp50SjIw2boKoduKmMEVuGKYAZ9hjQ.ttf",
      fontWeight: 600,
    },
  ],
})

// ── Provider icons — absolute URLs resolved at runtime ──────────

const PROVIDER_ICONS: Record<string, string> = {
  anthropic: "/anthropic-icon.jpg",
  openai: "/openai-icon.png",
  google: "/google-ai-icon.jpg",
}

const PROVIDER_LABELS: Record<string, string> = {
  anthropic: "Anthropic",
  openai: "Open AI",
  google: "Google AI",
}

// ── Styles ──────────────────────────────────────────────────────

const s = StyleSheet.create({
  page: {
    width: 595,
    height: 842,
    padding: 36,
    fontFamily: "Inter",
    backgroundColor: "#ffffff",
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 4,
    marginBottom: 24,
  },
  headerTitle: {
    fontSize: 16,
    fontWeight: 600,
    color: "rgba(8, 31, 64, 0.9)",
  },
  meta: {
    flexDirection: "column",
    gap: 8,
    paddingHorizontal: 4,
    marginBottom: 20,
  },
  metaRow: {
    flexDirection: "row",
    gap: 6,
  },
  metaLabel: {
    fontSize: 11,
    fontWeight: 500,
    color: "rgba(8, 31, 64, 0.9)",
  },
  metaValue: {
    fontSize: 11,
    fontWeight: 600,
    color: "rgba(8, 31, 64, 0.9)",
  },
  cards: {
    flexDirection: "column",
    gap: 14,
    marginBottom: 16,
  },
  card: {
    borderRadius: 10,
    borderWidth: 1,
    borderStyle: "solid",
    borderColor: "#E8E8E8",
  },
  cardHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 14,
    paddingVertical: 10,
    backgroundColor: "#fafbfc",
    borderTopLeftRadius: 9,
    borderTopRightRadius: 9,
  },
  cardProviderName: {
    fontSize: 12,
    fontWeight: 600,
    color: "#081f40",
  },
  cardIcon: {
    width: 18,
    height: 18,
    borderRadius: 999,
    objectFit: "cover",
  },
  cardBody: {
    flexDirection: "column",
    gap: 0,
    paddingVertical: 8,
  },
  modelRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    justifyContent: "space-between",
    paddingHorizontal: 14,
    paddingVertical: 8,
  },
  modelName: {
    flex: 1,
    paddingRight: 8,
    fontSize: 10,
    fontWeight: 400,
    color: "#081f40",
  },
  modelPrice: {
    fontSize: 10,
    fontWeight: 500,
    color: "#081f40",
    textAlign: "right",
  },
  divider: {
    height: 1,
    marginHorizontal: 14,
    backgroundColor: "rgba(8, 31, 64, 0.06)",
  },
  footer: {
    flexDirection: "column",
    gap: 6,
    paddingHorizontal: 4,
    marginTop: "auto",
  },
  footerRow: {
    flexDirection: "row",
    gap: 6,
  },
  footerText: {
    fontSize: 10,
    fontWeight: 400,
    color: "#081f40",
  },
  footerBold: {
    fontSize: 10,
    fontWeight: 500,
    color: "#081f40",
  },
})

// ── MosAIQ Logo (SVG paths from app-logo.tsx) ───────────────────

function MosAIQLogo() {
  return (
    <Svg width={64} height={22} viewBox="0 0 74 19">
      <Path
        fillRule="evenodd"
        d="M61.6619 12.9045V13.661C61.3372 13.1372 60.7909 12.8172 60.0824 12.8172C58.8866 12.8172 58.0009 13.7337 58.0009 14.8976C58.0009 16.076 58.8719 16.978 60.0824 16.978C60.7909 16.978 61.3372 16.6434 61.6619 16.1196V16.527C61.6619 17.3853 61.0714 17.9236 60.1414 17.9236C59.4181 17.9236 58.9161 17.6181 58.7095 17.0216L58.1337 17.2399C58.3995 18.0109 59.0638 18.491 60.1414 18.491C61.4995 18.491 62.3115 17.6908 62.3115 16.4688V12.9045H61.6619ZM71.5526 13.0063V13.7919C71.2279 13.2682 70.6817 12.9481 69.9731 12.9481C68.7773 12.9481 67.9064 13.821 67.9064 15.0285C67.9064 16.2506 68.7773 17.1671 69.9731 17.1671C70.6817 17.1671 71.2279 16.847 71.5526 16.2942V17.0798H72.1874V12.9917H71.5526V13.0063ZM66.3416 12.9626V15.5522C66.3268 16.076 65.8544 16.5852 65.1606 16.5852C64.452 16.5997 63.9944 16.1342 63.9944 15.4359V12.9626H63.3153V15.5086C63.3153 16.4833 63.9058 17.1817 64.9687 17.1817C65.5887 17.1817 66.0758 16.8907 66.3563 16.5124V17.0944H66.9911V12.9626H66.3416ZM55.6242 12.8172C54.9746 12.8172 54.4727 13.1081 54.207 13.5009V12.8899H53.587V17.0216H54.2513V14.4611C54.266 13.9083 54.7532 13.3991 55.447 13.3991C56.1704 13.3845 56.6132 13.8501 56.6132 14.6212V17.0216H57.2775V14.4902C57.2775 13.4864 56.6723 12.8172 55.6242 12.8172ZM73.2208 17.0362H73.9589V11.3623H73.2208V17.0362ZM49.8964 17.0362H50.6345V11.3623H49.8964V17.0362ZM51.6679 17.0362H52.406V12.9626H51.6679V17.0362ZM69.9731 16.5997C69.1316 16.5997 68.4968 15.9451 68.4968 15.0722C68.4968 14.2138 69.1316 13.5446 69.9731 13.5446C70.844 13.5446 71.4493 14.1702 71.4493 15.0722C71.4493 15.9741 70.844 16.5997 69.9731 16.5997ZM60.0824 16.4542C59.2409 16.4542 58.6061 15.7996 58.6061 14.9267C58.6061 14.0683 59.2409 13.3991 60.0971 13.3991C60.9533 13.3991 61.5586 14.0392 61.5586 14.9267C61.5586 15.8141 60.9533 16.4542 60.0824 16.4542ZM52.0369 12.2352C52.3322 12.2352 52.5536 12.0316 52.5536 11.7406C52.5536 11.4351 52.3322 11.2169 52.0369 11.2169C51.7417 11.2169 51.5203 11.4351 51.5203 11.7406C51.5203 12.0316 51.7417 12.2352 52.0369 12.2352Z"
        fill="#00AB7D"
      />
      <Path
        fillRule="evenodd"
        d="M40.3157 12.9627V15.3631C40.3157 15.7559 40.05 16.0323 39.6366 16.0323C39.2085 16.0323 38.9576 15.7559 38.9576 15.3631V12.9627H37.6437V15.5377C37.6437 16.4688 38.1752 17.1817 39.238 17.1817C39.6957 17.1817 40.109 17.0071 40.3895 16.7307V17.0798H41.6148V12.9627H40.3157ZM46.5158 17.0362H47.2392V15.9014H46.7963C46.4125 15.9014 46.1911 15.6832 46.1911 15.2904V14.0247H47.2097V12.9045H46.2354V11.7988H44.9215V12.4389C44.9215 12.7444 44.7739 12.9045 44.4639 12.9045H44.1244V14.0247H44.8329V15.4504C44.8477 16.3961 45.4087 17.0362 46.5158 17.0362ZM47.6821 17.0362H49.0107V12.9627H47.6821V17.0362ZM42.3676 17.0362H43.6962V11.3623H42.3676V17.0362ZM35.3261 12.8172C34.6913 12.8172 34.2484 13.0354 33.9975 13.3555C33.776 13.0063 33.3774 12.8172 32.7869 12.8172C32.285 12.8172 31.9012 12.9918 31.6355 13.2536V12.919H30.3955V17.0362H31.7093V14.6212C31.7093 14.3156 31.9012 13.9665 32.3588 13.9665C32.7869 13.9665 32.9789 14.3156 32.9789 14.7085V17.0216H34.2927V14.6066C34.2927 14.3156 34.4846 13.9519 34.9422 13.9519C35.3703 13.9519 35.5622 14.3011 35.5622 14.6939V17.0071H36.8761V14.4466C36.9056 13.5737 36.3742 12.8172 35.3261 12.8172ZM48.3464 12.3807C48.804 12.3807 49.1583 12.0461 49.1583 11.5806C49.1583 11.115 48.804 10.7804 48.3464 10.7804C47.8887 10.7804 47.5344 11.115 47.5344 11.5806C47.5344 12.0461 47.8887 12.3807 48.3464 12.3807Z"
        fill="#081F40"
      />
      <Path
        fillRule="evenodd"
        d="M26.5278 9.34002C25.7749 9.76192 24.9187 10.0092 23.9887 10.0092C21.1838 10.0092 18.8957 7.7688 18.8957 5.00462C18.8957 2.24044 21.1838 0 23.9887 0C24.8301 0 25.6273 0.203677 26.3211 0.552836V0.276419C26.3211 0.261871 26.3211 0.247322 26.3359 0.232774C26.3506 0.218226 26.3654 0.218225 26.3801 0.218225H29.0226C29.0521 0.218225 29.0816 0.247323 29.0816 0.276419V10.1402C29.0816 10.2857 29.0816 10.4166 29.0669 10.5621C28.8454 13.1226 26.6606 15.1448 23.9887 15.1448C20.2686 15.1448 19.2204 11.9587 19.1024 11.5514C19.1024 11.5223 19.1024 11.4932 19.1319 11.4786C19.4124 11.3186 20.9919 10.4166 21.3905 10.1984C21.4053 10.1838 21.4348 10.1838 21.4495 10.1984C21.4643 10.2129 21.4791 10.2275 21.4791 10.242C21.5381 11.5659 22.6453 12.6134 24.0034 12.6134C25.3911 12.6134 26.5278 11.5077 26.5278 10.1402C26.513 9.86376 26.5278 9.60189 26.5278 9.34002ZM7.97161 1.03293V0.218225C7.97161 0.189128 8.00114 0.160032 8.03066 0.160032H10.7026C10.7322 0.160032 10.7617 0.189128 10.7617 0.218225V9.76192C10.7617 9.79101 10.7322 9.82011 10.7026 9.82011H8.03066C8.00114 9.82011 7.97161 9.79101 7.97161 9.76192V9.32547C7.14493 9.8783 6.15586 10.1984 5.09298 10.1984C2.28815 10.1984 0 7.94338 0 5.1792C0 2.41502 2.28815 0.160032 5.09298 0.160032C6.17062 0.160032 7.15969 0.480095 7.97161 1.03293ZM45.822 10.0529C48.4054 10.0529 50.044 8.84537 50.044 6.8668C50.044 3.34611 44.9363 4.21901 44.9363 2.85147C44.9363 2.44412 45.2463 2.21134 45.8811 2.21134C46.5158 2.21134 46.9587 2.50231 47.1949 3.06969C47.2097 3.09879 47.2392 3.11334 47.2687 3.09879C47.6083 2.96786 49.3945 2.28409 49.7193 2.15315C49.7488 2.1386 49.7635 2.10951 49.7488 2.08041C49.3354 0.771061 47.9035 0 45.9254 0C43.4601 0 41.8953 1.13477 41.8953 2.9824C41.8953 6.27032 47.003 5.54291 47.003 7.05593C47.003 7.49238 46.6339 7.7688 45.9254 7.7688C44.951 7.7688 44.3015 7.33235 44.0358 6.57584C44.0358 6.56129 44.021 6.54674 44.0063 6.54674C43.9915 6.54674 43.9767 6.53219 43.962 6.54674C43.6224 6.67767 41.851 7.3469 41.5114 7.46328C41.4819 7.47783 41.4672 7.50693 41.4819 7.53602C42.0724 9.17998 43.6372 10.0529 45.822 10.0529ZM35.5032 0.0145492C38.308 0.0145492 40.5962 2.26954 40.5962 5.03372C40.5962 7.79789 38.308 10.0529 35.5032 10.0529C32.6984 10.0529 30.4102 7.79789 30.4102 5.03372C30.4102 2.26954 32.6984 0.0145492 35.5032 0.0145492ZM15.7513 1.07658C15.7513 1.07658 15.7513 0.494643 15.7513 0.305515C15.7513 0.276419 15.7218 0.247323 15.6923 0.247323C15.3085 0.247323 13.286 0.247323 12.9022 0.247323C12.8727 0.247323 12.8432 0.276419 12.8432 0.305515C12.8432 1.07658 12.8432 9.0636 12.8432 9.83466C12.8432 9.84921 12.8432 9.86376 12.8579 9.8783C12.8727 9.89285 12.8874 9.89285 12.9022 9.89285C13.3008 9.89285 15.4856 9.89285 15.8694 9.89285C15.8989 9.89285 15.9285 9.86375 15.9285 9.83466C15.9285 9.26727 15.9285 4.7282 15.9285 4.7282C15.9285 3.05515 18.0099 2.88057 18.3938 2.86602C18.4233 2.86602 18.4528 2.83692 18.4528 2.80782C18.4528 2.44412 18.4528 0.436449 18.4528 0.0727415C18.4528 0.0581932 18.4528 0.0436467 18.438 0.0290984C18.4233 0.0145501 18.4085 0.0145492 18.3938 0.0145492C17.3309 0.0290975 16.4009 0.450999 15.7513 1.07658ZM5.16679 1.76035C6.71682 1.76035 7.97161 2.99695 7.97161 4.52453C7.97161 5.89207 6.95302 7.04138 5.62442 7.24506C5.3587 7.2887 5.16679 7.50693 5.16679 7.7688V9.0345V8.6126C3.61675 8.6126 2.39148 7.37599 2.36196 5.84842C2.33244 3.94259 3.95628 3.34611 4.75344 3.15698C5.0044 3.09879 5.16679 2.88057 5.16679 2.63324V1.76035ZM23.7672 2.48776C25.1549 2.48776 26.2768 3.59343 26.2768 4.96097C26.2768 6.32852 25.1549 7.43419 23.7672 7.43419C22.3796 7.43419 21.2576 6.32852 21.2576 4.96097C21.2576 3.59343 22.3796 2.48776 23.7672 2.48776ZM35.4294 2.48776C36.8171 2.48776 37.939 3.59343 37.939 4.96097C37.939 6.32852 36.8171 7.43419 35.4294 7.43419C34.0417 7.43419 32.9198 6.32852 32.9198 4.96097C32.9198 3.59343 34.0417 2.48776 35.4294 2.48776ZM5.16679 1.76035C5.16679 1.77489 5.16679 1.7749 5.16679 1.7749C5.16679 1.76035 5.16679 1.76035 5.16679 1.76035Z"
        fill="#081F40"
      />
    </Svg>
  )
}

// ── Provider Card for PDF ───────────────────────────────────────

function ProviderCardPdf({ group }: { group: ProviderGroup }) {
  const label = PROVIDER_LABELS[group.provider] ?? group.provider
  const iconSrc =
    typeof window !== "undefined"
      ? `${window.location.origin}${PROVIDER_ICONS[group.provider] ?? "/placeholder-logo.png"}`
      : PROVIDER_ICONS[group.provider] ?? "/placeholder-logo.png"

  return (
    <View style={s.card}>
      <View style={s.cardHeader}>
        <Text style={s.cardProviderName}>{label}</Text>
        <Image src={iconSrc} style={s.cardIcon} />
      </View>
      <View style={s.cardBody}>
        {group.models.map((m, idx) => (
          <View key={m.model}>
            {idx > 0 && <View style={s.divider} />}
            <View style={s.modelRow}>
              <Text style={s.modelName}>{formatModelName(m.model)}</Text>
              <Text style={s.modelPrice}>{formatCost(m.estimated_total_cost)}</Text>
            </View>
          </View>
        ))}
      </View>
    </View>
  )
}

// ── PDF Document ────────────────────────────────────────────────

export interface PricingPdfProps {
  clientName: string
  summaryText: string
  providers: ProviderGroup[]
  generatedDate: string
}

export function PricingPdfDocument({
  clientName,
  summaryText,
  providers,
  generatedDate,
}: PricingPdfProps) {
  return (
    <Document>
      <Page size="A4" style={s.page}>
        {/* Header: Logo + Title */}
        <View style={s.header}>
          <MosAIQLogo />
          <Text style={s.headerTitle}>Pricing Overview</Text>
        </View>

        {/* Meta: Client + Estimate summary */}
        <View style={s.meta}>
          <View style={s.metaRow}>
            <Text style={s.metaLabel}>Client:</Text>
            <Text style={s.metaValue}>{clientName}</Text>
          </View>
          <Text style={s.metaLabel}>{summaryText}</Text>
        </View>

        {/* Provider cards */}
        <View style={s.cards}>
          {providers.map((g) => (
            <ProviderCardPdf key={g.provider} group={g} />
          ))}
        </View>

        {/* Footer */}
        <View style={s.footer}>
          <View style={s.footerRow}>
            <Text style={s.footerText}>Generated on:</Text>
            <Text style={s.footerBold}>{generatedDate}</Text>
          </View>
          <Text style={s.footerText}>
            Prices shown in <Text style={s.footerBold}>USD</Text>
          </Text>
        </View>
      </Page>
    </Document>
  )
}
