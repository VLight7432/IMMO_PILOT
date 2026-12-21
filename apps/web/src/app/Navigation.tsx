import type { ReactNode } from "react";

export type Brand = "PUBLIC" | "BUSINESS" | "HOME" | "AGENCY";
export type Translator = (key: string) => string;
export type NavigationItem = [key: string, icon: string, label: string];
const nav = (key: string, icon: string, label: string): NavigationItem => [key, icon, label];

type NavigationProps = {
  brand: Brand;
  section: string;
  portalOverview: boolean;
  t: Translator;
  onNavigate: (section: string) => void;
};

const brandNavigation = (brand: Brand): NavigationItem[] => {
  if (brand === "PUBLIC") return [["brand-analysis", "▥", "Énergie & occupation"], ["brand-reports", "▤", "Rapports institutionnels"]];
  if (brand === "BUSINESS") return [["brand-analysis", "⇄", "Comparaison multisites"], ["brand-maintenance", "⚒", "Maintenance"]];
  if (brand === "HOME") return [["brand-analysis", "€", "Budget du logement"], ["brand-loans", "⌁", "Crédits immobiliers"]];
  return [["agency", "◎", "CRM & transactions"], ["agency-mandates", "▣", "Mandats"]];
};

export function getNavigationGroups(brand: Brand, portalOverview: boolean, t: Translator): NavigationItem[][] {
  const core: NavigationItem[] = [
    ["dashboard", "◫", t("dashboard")], ["properties", "⌂", t("properties")],
    ["expenses", "▤", t("expenses")], ["contracts", "▧", t("contracts")],
    ["sites", "▦", t("sites")], ["members", "♙", t("members")], ["documents", "▤", t("documents")],
  ];
  const operations: NavigationItem[] = [
    ["maintenance", "⚒", t("maintenance")], ["interactions", "↔", "Interactions"],
    ["recommendations", "✧", t("recommendations")], ["alerts", "!", t("alerts")],
    ...brandNavigation(brand),
    ...(brand === "HOME" ? [nav("loans", "⌁", t("loans")), nav("leases", "⌂", t("leases")), nav("comparators", "⇄", t("comparators"))] : []),
    ...(portalOverview ? [nav("portal", "▣", "Portail")] : []),
    ...(brand === "BUSINESS" ? [nav("business-costs", "◉", t("businessCosts"))] : []),
    ...(brand === "AGENCY" ? [nav("agency-tasks", "✓", "Relances")] : []),
    ...(brand !== "PUBLIC" ? [nav("scenarios", "⇄", t("scenario"))] : []),
    ["exports", "⇩", t("exports")], ["subscription", "◈", t("subscription")], ["settings", "⚙", t("settings")],
  ];
  return [core, operations];
}

export function getActiveNavigationLabel(
  groups: NavigationItem[][],
  section: string,
  t: Translator,
): string {
  return groups.flat().find(([key]) => key === section)?.[2]
    || ({ dashboard: t("overview"), settings: t("settings"), subscription: t("subscription") } as Record<string, string>)[section]
    || t("overview");
}

function NavigationItemButton({
  item,
  active,
  onNavigate,
}: {
  item: NavigationItem;
  active: boolean;
  onNavigate: (section: string) => void;
}) {
  const [key, icon, label] = item;
  return <button
    className={`nav-item ${active ? "active" : ""}`}
    aria-label={label}
    title={label}
    aria-current={active ? "page" : undefined}
    onClick={() => onNavigate(key)}
  >
    <span className="nav-icon" aria-hidden="true">{icon}</span><span>{label}</span>
  </button>;
}

export default function Navigation({ brand, section, portalOverview, t, onNavigate }: NavigationProps): ReactNode {
  const [core, operations] = getNavigationGroups(brand, portalOverview, t);
  return <aside className="sidebar">
    <div className="brand-mark">IP</div>
    <div className="side-title">IMMO-PILOT</div>
    <div className="side-caption">REAL ESTATE INTELLIGENCE</div>
    <nav>
      <div className="nav-group"><span className="nav-group-label">Pilotage</span>{core.map(item => <NavigationItemButton key={item[0]} item={item} active={section === item[0]} onNavigate={onNavigate} />)}</div>
      <div className="nav-group"><span className="nav-group-label">Opérations</span>{operations.map(item => <NavigationItemButton key={item[0]} item={item} active={section === item[0]} onNavigate={onNavigate} />)}</div>
    </nav>
    <div className="sidebar-bottom">Socle commun · MVP 0.1</div>
  </aside>;
}
