import { useEffect, useMemo, useState } from "react";
import type { User as SupabaseUser } from "@supabase/supabase-js";
import type { FormEvent } from "react";
import { API_BASE_URL, apiFetch, bearerHeaders } from "./api/client";
import ErrorBoundary from "./ErrorBoundary";
import { supabase, supabaseAuthConfigured } from "./lib/supabase";

type Brand = "PUBLIC" | "BUSINESS" | "HOME" | "AGENCY";
type Summary = {
  property_count: number;
  total_surface_m2: number;
  total_expenses: number;
  currency: string;
  average_cost_per_m2: number;
  occupied_property_count: number;
  vacant_property_count: number;
  upcoming_contract_count: number;
  expense_count: number;
  excluded_currency_count: number;
  monthly_average: number;
  total_occupants: number;
  occupancy_rate: number;
  average_cost_per_occupant: number;
};
type HomeBudget = {
  monthly_expenses: number;
  annual_expenses: number;
  monthly_debt_service: number;
  monthly_interest_cost: number;
  monthly_principal_repayment: number;
  outstanding_principal: number;
  currency: string;
};
type EnergySummary = { energy_type: string; unit: string; total_consumption: number; total_cost: number; currency: string };
type ExpenseForecast = { method: string; historical_months: number; baseline_monthly: number; points: { month: string; amount: number }[] };
type ExecutiveReport = { property_count: number; total_surface_m2: number; total_expenses: number; occupancy_rate: number; energy_cost: number; open_maintenance_count: number; pending_recommendation_count: number; potential_savings: number; currency: string };
type Benchmark = { available: boolean; reason?: string; brand: Brand; sample_size: number; median_cost_per_m2?: number | null; organization_cost_per_m2?: number | null };
type Maintenance = { id: number; property_id: number; assigned_user_id: number | null; title: string; priority: string; status: string; due_date: string | null; estimated_cost: number; currency: string };
type Expense = {
  id: number; property_id: number; category: string; description: string; supplier: string;
  amount_excl_tax: number | null; amount: number; currency: string; expense_date: string;
  payment_date: string | null; period_start: string | null; period_end: string | null;
  status: "planned" | "estimated" | "paid" | "overdue" | "cancelled";
  recurring: boolean; estimated: boolean; capital_component: number | null; interest_component: number | null;
};
type Property = {
  id: number; name: string; brand: Brand; property_type: string;
  address: string; city: string; country: string; surface_m2: number; status: string; estimated_value?: number | null;
  site_id?: number | null; postal_code?: string; surface_unit?: string; ownership_mode?: string;
  acquisition_date?: string | null; construction_year?: number | null; occupant_count?: number | null;
  notes?: string; archived?: boolean;
};
type PropertyEditForm = {
  name: string; brand: Brand; site_id: string; property_type: string; address: string; city: string;
  country: string; postal_code: string; surface_unit: string; surface_m2: string; status: string;
  ownership_mode: string; acquisition_date: string; estimated_value: string; construction_year: string;
  occupant_count: string; notes: string; archived: boolean;
};
type Contract = {
  id: number; property_id: number; contract_type: string; supplier: string;
  reference: string; start_date: string; end_date: string | null; amount: number; currency: string;
  payment_frequency: string; notice_days: number; status: "draft" | "active" | "suspended" | "terminated" | "expired"; notes: string;
};
type Recommendation = {
  id: number; property_id: number | null; title: string; description: string; rule: string; potential_saving: number;
  confidence: string; status: string; generated_at: string;
};
type Alert = { kind: string; title: string; severity: string; message: string; due_date: string | null };
type Site = { id: number; name: string; code: string; site_type: string; parent_id: number | null; is_active: boolean };
type SiteDashboardRow = { site_id: number | null; site_name: string; property_count: number; total_surface_m2: number; total_expenses: number; total_occupants: number; cost_per_m2: number; cost_per_occupant: number };
type Member = { id: number; user_id: number; organization_id: number; site_id: number | null; role: string; is_active: boolean };
type DocumentItem = { id: number; filename: string; content_type: string; size_bytes: number; property_id: number | null; retention_until: string | null };
type Loan = { id: number; name: string; lender: string; principal: number; outstanding_principal: number; monthly_payment: number; next_payment_date: string | null; currency: string; status: string };
type Lease = { id: number; property_id: number; tenant_name: string; tenant_email: string; monthly_rent: number; currency: string; start_date: string; end_date: string | null; status: string };
type Subscription = { product: string; plan: string; status: string; current_period_end: string | null };
type StripePlan = { plan: string; price_id: string; brand: string; name: string; display_price: string; custom: boolean; recommended: boolean; features?: string[]; status?: string; limitations?: string[] };
type Entitlements = { brand: Brand; plan: string; features: string[]; limits: { max_properties: number | null; max_users: number | null; max_storage_mb: number | null; max_agency_tasks: number | null }; status: string; readiness?: { status: string; limitations: string[] } };
type Readiness = { overall_ready: boolean; checks: Record<string, { ready: boolean; label: string }> };
type ComplianceReadiness = { overall_ready: boolean; checks: Record<string, { ready: boolean; label: string; evidence: string }>; limitations: string[] };
type BusinessCost = { id: number; activity: string; employee_count: number; amount: number; currency: string; period_start: string; period_end: string; notes: string };
type BusinessCostSummary = { currency: string; total_amount: number; total_employees: number; cost_per_employee: number };
type ScenarioDraft = { name: string; reference_cost: string; estimated_cost: string; implementation_cost: string; transition_cost: string; analysis_months: string };
type ScenarioComparison = { name: string; analysis_months: number; gross_saving: number; net_saving: number; payback_months: number | null };
type ImportResult = { preview: boolean; detected_rows: number; imported_rows: number; rejected_rows: number; duplicate_potentials: number; ocr_required: boolean; rejections: { line: number; reason: string }[] };
type InsuranceOfferDraft = { provider: string; annual_premium: string; deductible: string; expected_claims: string; coverage_score: string };
type EnergyOfferDraft = { provider: string; annual_cost: string; setup_cost: string; renewable_score: string };
type ComparatorResult = { provider: string; first_year_cost: number; coverage_score?: number; renewable_score?: number };
type Organization = { id: number; name: string; brand: Brand };
type Language = "fr" | "en" | "nl" | "de" | "es" | "it" | "pt";
type AssistantResponse = { answer: string; sources: string[]; missing_data: string[] };
type AgencyContact = { id: number; full_name: string; email: string; phone: string; contact_type: string; status: string; source: string; notes: string };
type AgencyOpportunity = { id: number; title: string; contact_id: number | null; property_id: number | null; stage: string; amount: number | null; probability: number; expected_close: string | null; notes: string };
type AgencyMandate = { id: number; property_id: number; contact_id: number | null; mandate_type: string; status: string; reference: string; start_date: string | null; end_date: string | null; fee_percent: number | null; fixed_fee: number | null; notes: string };
type AgencyTask = { id: number; contact_id: number | null; opportunity_id: number | null; mandate_id: number | null; title: string; task_type: string; status: string; priority: string; due_date: string | null; notes: string };
type AgencyDashboard = { contact_count: number; active_contact_count: number; opportunity_count: number; open_opportunity_count: number; pipeline_amount: number; weighted_pipeline: number; active_mandate_count: number; draft_mandate_count: number; stage_counts: Record<string, number>; won_count: number; conversion_rate: number | null };
type AgencyAnalytics = { sales: { opportunities: number; won: number; conversion_rate: number; pipeline_amount: number; weighted_pipeline_amount: number }; visits: { total: number; completed: number; no_show: number; no_show_rate: number }; listings: { total: number; published_publications: number; publication_success_rate: number }; operations: { open_tasks: number; overdue_tasks: number }; rental: { billed_total: number; collected_total: number; collection_rate: number } };
type AgencyActionPlan = { count: number; overdue_count: number; actions: { kind: string; resource_id: number; title: string; due_date: string; priority: string; status: string; detail: string }[] };
type PortalOverview = { properties: { id: number; name: string; address: string; city: string }[]; leases: { id: number; property_id: number; tenant_name: string; monthly_rent: number; currency: string; start_date: string; end_date: string | null; status: string }[]; charges: { id: number; lease_id: number; period_start: string; period_end: string; total_amount: number; paid_amount: number; status: string; receipt_number: string | null }[]; payments: { id: number; charge_id: number; amount: number; paid_at: string; method: string; reference: string }[]; summary: { lease_count: number; billed_total: number; paid_total: number; outstanding_total: number } };
type ServiceRequestCategory = "maintenance" | "plumbing" | "electrical" | "heating" | "water_damage" | "access" | "other";
type ServiceRequestPriority = "low" | "normal" | "high" | "urgent";
type ServiceRequestStatus = "open" | "in_progress" | "resolved" | "closed";
type ServiceRequest = { id: number; property_id: number; lease_id: number; title: string; description: string; category: ServiceRequestCategory; priority: ServiceRequestPriority; status: ServiceRequestStatus; requester_user_id: number; created_at: string; updated_at: string };
type StakeholderInteraction = { id: number; property_id: number; stakeholder_type: "owner" | "tenant" | "insurer" | "provider"; stakeholder_name: string; contact_email: string; channel: string; direction: "inbound" | "outbound"; subject: string; message: string; status: "open" | "waiting" | "resolved" | "archived"; next_action_date: string | null; created_at: string; updated_at: string };
type PortalOverviewWithRole = PortalOverview & { role?: "owner" | "tenant" };
type GuidedAction = { title: string; detail: string; section: string; priority: "high" | "normal" };
const API = API_BASE_URL;
const assetUrl = (path: string) => `${import.meta.env.BASE_URL}${path}`;
const stripePlanImages: Record<string, string> = {
  PUBLIC: assetUrl("offer-public.jpg"),
  BUSINESS: assetUrl("offer-business.jpg"),
  HOME: assetUrl("offer-home.jpg"),
  AGENCY: assetUrl("offer-business.jpg")
};
const translations: Record<Language, Record<string, string>> = {
  fr: {
    dashboard: "Tableau de bord", properties: "Biens immobiliers", expenses: "Dépenses",
    contracts: "Contrats", recommendations: "Recommandations", alerts: "Alertes",
    analysis: "Analyse", exports: "Exports", settings: "Paramètres", logout: "Déconnexion",
    workspace: "ESPACE DE PILOTAGE", overview: "Vue d'ensemble", language: "EN",
    sites: "Sites", members: "Membres", documents: "Documents", maintenance: "Maintenance",
    loans: "Crédits", leases: "Gestion locative", businessCosts: "Coûts activité", subscription: "Abonnement",
    selectProduct: "Sélectionner un produit", portfolioView: "VUE PORTEFEUILLE", savedData: "Données enregistrées",
    allPeriods: "Toutes périodes", assets: "actif(s)", portfolio: "Portefeuille immobilier",
    portfolioHelp: "Suivi des actifs, coûts et échéances", addProperty: "Ajouter un bien",
    importData: "Importer des données", viewMap: "Voir la carte", apiCheck: "Vérifiez que l'API est démarrée.",
    loading: "Chargement des données…", benchmark: "BENCHMARK ANONYMISÉ", propertyCost: "Coût immobilier au m²",
    noBenchmark: "Benchmark indisponible", benchmarkReason: "Cinq organisations comparables sont nécessaires.",
    anonymizedSample: "Échantillon anonymisé", noProperty: "Aucun bien enregistré",
    addPropertyHint: "Les biens ajoutés via l'API apparaîtront ici.", addFirstPropertyAction: "Ajouter mon premier bien", propertyComposition: "COMPOSITION DU PARC",
    assetTypes: "Typologie des actifs", noAsset: "Aucun actif renseigné", addAssetHint: "Ajoutez un bien pour construire le portefeuille.",
    occupancyState: "ÉTAT D’OCCUPATION", availability: "Disponibilité des actifs", occupied: "Bien(s) occupé(s)",
    vacant: "Bien(s) vacant(s)", openMaintenance: "Maintenance ouverte", upcoming: "Échéance(s) proche(s)",
    login: "Connexion", createSpace: "Créer votre espace", secureSpace: "Accédez à votre espace immobilier sécurisé.",
    signupBrand: "Type d’espace", signupBrandHome: "Propriétaire (HOME)", signupBrandBusiness: "Équipe immobilière (BUSINESS)",
    createDemo: "Créez un compte et une organisation de démonstration.", signIn: "Se connecter",
    createAccount: "Créer le compte",     alreadyAccount: "J’ai déjà un compte", askAssistant: "Question à l’assistant",
    comparators: "Comparateurs", scenario: "Simulateur", publicTagline: "Piloter le patrimoine public.", publicDescription: "Inventaire, dépenses et optimisation des bâtiments publics.",
    propertySection: "Biens immobiliers", newProperty: "Nouveau bien", map: "Cartographie", expensesSection: "Nouvelle dépense",
    activeContracts: "Contrats actifs", organization: "Organisation", conformity: "Conformité", operations: "Exploitation",
    homeLoans: "Crédits immobiliers", rentalManagement: "Gestion locative", businessCostSection: "Coûts par activité et salarié",
    intelligence: "INTELLIGENCE IMMOBILIÈRE", recommendationsSection: "Recommandations basées sur les règles",
    alertsSection: "Centre d’alertes", financialAnalysis: "Analyse financière", exportSection: "Exporter les données",
    account: "Compte", sessionSettings: "Paramètres de session", add: "Ajouter", save: "Enregistrer",
    chooseProperty: "Choisir un bien", noData: "Aucune donnée", noAlerts: "Aucune alerte",
    noRecommendations: "Aucune recommandation active", open: "Ouvrir", delete: "Supprimer",
    deactivate: "Désactiver", complete: "Terminer", analyze: "Analyser",
    sessionLoading: "Chargement de la session…", sessionError: "Impossible de récupérer la session.",
    organizationLoadError: "Impossible de charger l’organisation.", noOrganization: "Aucune organisation associée au compte.",
    dataLoadError: "Impossible de charger les données.", assistantUnavailable: "Assistant indisponible",
    exportUnavailable: "Export indisponible.", personalExportError: "Export des données personnelles impossible",
    personalExportDone: "Export personnel téléchargé.", personalDeleteError: "Suppression des données personnelles impossible",
    confirmDeleteAccount: "Cette action désactive le compte local et retire ses appartenances. Continuer ?",
    createPropertyError: "Impossible de créer le bien.", propertyAdded: "Bien ajouté.",
    saveExpenseError: "Impossible d’enregistrer la dépense.", expenseSaved: "Dépense enregistrée.",
    createSiteError: "Impossible de créer le site.", addMemberError: "Impossible d’ajouter le membre.",
    createMaintenanceError: "Impossible de créer l’intervention.", saveLoanError: "Impossible d’enregistrer le crédit.",
    saveBusinessCostError: "Impossible d’enregistrer le coût BUSINESS.", saveLeaseError: "Impossible d’enregistrer le bail.",
    uploadDocumentError: "Impossible de téléverser le document.", importFileError: "Impossible d’importer le fichier",
    ocrRequired: "PDF lisible mais sans texte extractible : un traitement OCR est nécessaire.",
    importSummary: "ligne(s) importée(s), ligne(s) rejetée(s).", invalidData: "Donnée invalide",
    assistantTitle: "Interrogez vos données immobilières", assistantSources: "Sources",
    missingData: "Données manquantes", assistantDisclaimer: "RÈGLES DÉTERMINISTES — AUCUNE PROMESSE D’ÉCONOMIE",
    sessionControl: "Session Bearer et isolation organisationnelle activées", personalData: "Télécharger mes données personnelles",
    eraseData: "Effacer mes données personnelles", deleteOrganization: "Supprimer définitivement l’organisation",
    user: "Utilisateur", activeOrganization: "Organisation active", accessControl: "Contrôle d’accès",
    confirmDeleteOrganization: "Supprimer définitivement cette organisation et toutes ses données ?",
    recordedProperties: "Biens enregistrés", totalSurface: "Surface totale", declaredSurface: "Surface déclarée",
    recordedExpenses: "Dépenses enregistrées", enteredExpenses: "Somme des dépenses saisies",
    averageCost: "Coût moyen au m²", simplifiedMvp: "Indicateur simplifié MVP", occupancy: "Occupation",
    occupiedAssets: "biens occupés", costPerOccupant: "Coût par occupant", occupants: "occupant(s)",
    monthlyBudget: "Budget mensuel", charges: "Charges", capital: "Capital", outstandingDebt: "Capital restant dû",
    recordedLoans: "Crédits enregistrés", upcomingDeadlines: "Échéances proches", contracts90: "Contrats sous 90 jours",
    yourCost: "Votre coût au m²", organizationData: "Données de votre organisation",
    comparableMedian: "Médiane comparable", noOrganizationIds: "Aucun identifiant d’organisation n’est exposé.",
    eurOnly: "Les montants sont calculés uniquement en EUR.", typeCount: "type(s)",
    recentProperties: "Biens récents", noRecordedProperty: "Aucun bien enregistré",
    apiPropertiesHint: "Les biens ajoutés via l'API apparaîtront ici.", analysisCenter: "Centre d'analyse",
    monthlyAverage: "Moyenne mensuelle", currentPeriod: "Période courante", analyzedExpenses: "Dépenses analysées",
    recordedLines: "Lignes comptabilisées", otherCurrencies: "Autres devises", excluded: "Non converties",
    forecast: "Prévision des prochains mois", calculationInProgress: "Calcul en cours",
    currencyDisclaimer: "Les montants dans une autre devise ne sont pas additionnés sans taux de conversion explicite.",
    forecastDisclaimer: "La prévision est indicative et basée uniquement sur l’historique disponible.",
    totalExpenses: "Dépenses totales", trackedArea: "Surface suivie", trackedItems: "Éléments suivis",
    activeAssets: "Patrimoine actif", attachedProperties: "Biens rattachés", trackedEnergy: "Énergie suivie",
    energyTypes: "Types d'énergie", energyPerformance: "PERFORMANCE ÉNERGÉTIQUE", consumptionBySource: "Consommation par source",
    noEnergyData: "Aucune donnée énergétique", addReadings: "Ajoutez des relevés pour suivre la consommation et les coûts.",
    multisite: "MULTISITE", siteComparison: "Comparaison des sites", noComparableSite: "Aucun site comparable",
    addSitesHint: "Ajoutez des sites et des biens pour consolider les indicateurs.",
    exportProperties: "Biens immobiliers", exportExpenses: "Dépenses", questionAssistant: "Question à l’assistant",
    agencyTagline: "Développer et piloter votre agence.", agencyDescription: "CRM, mandats, prospects et transactions immobilières dans un même espace.",
    businessTagline: "Maîtriser les coûts immobiliers.", businessDescription: "Une vision consolidée de vos sites, bâtiments et engagements.",
    homeTagline: "Comprendre le coût de son logement.", homeDescription: "Centralisez vos biens, vos dépenses et votre budget immobilier.",
    portalRequests: "Demandes de service", portalRequestNew: "Nouvelle demande", portalRequestTitle: "Titre de la demande",
    portalRequestDescription: "Décrivez le problème", portalRequestCategory: "Catégorie", portalRequestPriority: "Priorité",
    portalRequestProperty: "Bien concerné", portalRequestSubmit: "Envoyer la demande", portalRequestEmpty: "Aucune demande de service.",
    portalRequestCreated: "Demande envoyée.", portalRequestStatus: "Statut", portalRequestUpdate: "Mettre à jour",
    portalRequestOwnerIntro: "Suivez les demandes signalées par les locataires.", portalRequestTenantIntro: "Signalez un problème à votre gestionnaire.",
    requestCategoryMaintenance: "Maintenance", requestCategoryPlumbing: "Plomberie", requestCategoryElectrical: "Électricité",
    requestCategoryHeating: "Chauffage", requestCategoryWaterDamage: "Dégât des eaux", requestCategoryAccess: "Accès", requestCategoryOther: "Autre"
  },
  en: {
    dashboard: "Dashboard", properties: "Properties", expenses: "Expenses",
    contracts: "Contracts", recommendations: "Recommendations", alerts: "Alerts",
    analysis: "Analysis", exports: "Exports", settings: "Settings", logout: "Sign out",
    workspace: "CONTROL CENTER", overview: "Overview", language: "FR",
    sites: "Sites", members: "Members", documents: "Documents", maintenance: "Maintenance",
    loans: "Loans", leases: "Rental management", businessCosts: "Activity costs", subscription: "Subscription",
    selectProduct: "Select a product", portfolioView: "PORTFOLIO VIEW", savedData: "Recorded data",
    allPeriods: "All periods", assets: "asset(s)", portfolio: "Real estate portfolio",
    portfolioHelp: "Track assets, costs and deadlines", addProperty: "Add a property",
    importData: "Import data", viewMap: "View map", apiCheck: "Check that the API is running.",
    loading: "Loading data…", benchmark: "ANONYMIZED BENCHMARK", propertyCost: "Real estate cost per m²",
    noBenchmark: "Benchmark unavailable", benchmarkReason: "Five comparable organizations are required.",
    anonymizedSample: "Anonymized sample", noProperty: "No property recorded",
    addPropertyHint: "Properties added through the API will appear here.", addFirstPropertyAction: "Add my first property", propertyComposition: "PORTFOLIO COMPOSITION",
    assetTypes: "Asset types", noAsset: "No asset recorded", addAssetHint: "Add a property to build the portfolio.",
    occupancyState: "OCCUPANCY STATUS", availability: "Asset availability", occupied: "Occupied asset(s)",
    vacant: "Vacant asset(s)", openMaintenance: "Open maintenance", upcoming: "Upcoming deadline(s)",
    login: "Sign in", createSpace: "Create your workspace", secureSpace: "Access your secure real estate workspace.",
    createDemo: "Create an account and a demo organization.", signIn: "Sign in",
    signupBrand: "Space type", signupBrandHome: "Owner (HOME)", signupBrandBusiness: "Real-estate team (BUSINESS)",
    createAccount: "Create account", alreadyAccount: "I already have an account", askAssistant: "Ask the assistant",
    comparators: "Comparators", scenario: "Scenario planner", publicTagline: "Manage public property.", publicDescription: "Inventory, expenses and optimization of public buildings.",
    propertySection: "Properties", newProperty: "New property", map: "Map", expensesSection: "New expense",
    activeContracts: "Active contracts", organization: "Organization", conformity: "Compliance", operations: "Operations",
    homeLoans: "Mortgage loans", rentalManagement: "Rental management", businessCostSection: "Costs by activity and employee",
    intelligence: "REAL ESTATE INTELLIGENCE", recommendationsSection: "Rule-based recommendations",
    alertsSection: "Alert center", financialAnalysis: "Financial analysis", exportSection: "Export data",
    account: "Account", sessionSettings: "Session settings", add: "Add", save: "Save",
    chooseProperty: "Choose a property", noData: "No data", noAlerts: "No alerts",
    noRecommendations: "No active recommendations", open: "Open", delete: "Delete",
    deactivate: "Deactivate", complete: "Complete", analyze: "Analyze",
    sessionLoading: "Loading session…", sessionError: "Unable to retrieve the session.",
    organizationLoadError: "Unable to load the organization.", noOrganization: "No organization is associated with this account.",
    dataLoadError: "Unable to load data.", assistantUnavailable: "Assistant unavailable",
    exportUnavailable: "Export unavailable.", personalExportError: "Unable to export personal data",
    personalExportDone: "Personal export downloaded.", personalDeleteError: "Unable to delete personal data",
    confirmDeleteAccount: "This action disables the local account and removes its memberships. Continue?",
    createPropertyError: "Unable to create the property.", propertyAdded: "Property added.",
    saveExpenseError: "Unable to save the expense.", expenseSaved: "Expense saved.",
    createSiteError: "Unable to create the site.", addMemberError: "Unable to add the member.",
    createMaintenanceError: "Unable to create the intervention.", saveLoanError: "Unable to save the loan.",
    saveBusinessCostError: "Unable to save the BUSINESS cost.", saveLeaseError: "Unable to save the lease.",
    uploadDocumentError: "Unable to upload the document.", importFileError: "Unable to import the file",
    ocrRequired: "Readable PDF without extractable text: OCR processing is required.",
    importSummary: "row(s) imported, row(s) rejected.", invalidData: "Invalid data",
    assistantTitle: "Ask questions about your real estate data", assistantSources: "Sources",
    missingData: "Missing data", assistantDisclaimer: "DETERMINISTIC RULES — NO SAVINGS PROMISE",
    sessionControl: "Bearer session and organization isolation enabled", personalData: "Download my personal data",
    eraseData: "Erase my personal data", deleteOrganization: "Permanently delete the organization",
    user: "User", activeOrganization: "Active organization", accessControl: "Access control",
    confirmDeleteOrganization: "Permanently delete this organization and all its data?",
    recordedProperties: "Recorded properties", totalSurface: "Total area", declaredSurface: "Declared area",
    recordedExpenses: "Recorded expenses", enteredExpenses: "Sum of entered expenses",
    averageCost: "Average cost per m²", simplifiedMvp: "Simplified MVP indicator", occupancy: "Occupancy",
    occupiedAssets: "occupied asset(s)", costPerOccupant: "Cost per occupant", occupants: "occupant(s)",
    monthlyBudget: "Monthly budget", charges: "Charges", capital: "Principal", outstandingDebt: "Outstanding principal",
    recordedLoans: "Recorded loans", upcomingDeadlines: "Upcoming deadlines", contracts90: "Contracts within 90 days",
    yourCost: "Your cost per m²", organizationData: "Organization data",
    comparableMedian: "Comparable median", noOrganizationIds: "No organization identifier is exposed.",
    eurOnly: "Amounts are calculated in EUR only.", typeCount: "type(s)",
    recentProperties: "Recent properties", noRecordedProperty: "No property recorded",
    apiPropertiesHint: "Properties added through the API will appear here.", analysisCenter: "Analysis center",
    monthlyAverage: "Monthly average", currentPeriod: "Current period", analyzedExpenses: "Analyzed expenses",
    recordedLines: "Recorded lines", otherCurrencies: "Other currencies", excluded: "Excluded",
    forecast: "Forecast for the coming months", calculationInProgress: "Calculation in progress",
    currencyDisclaimer: "Amounts in another currency are not added without an explicit exchange rate.",
    forecastDisclaimer: "The forecast is indicative and based only on available history.",
    totalExpenses: "Total expenses", trackedArea: "Tracked area", trackedItems: "Tracked items",
    activeAssets: "Active portfolio", attachedProperties: "Attached properties", trackedEnergy: "Tracked energy",
    energyTypes: "Energy types", energyPerformance: "ENERGY PERFORMANCE", consumptionBySource: "Consumption by source",
    noEnergyData: "No energy data", addReadings: "Add readings to track consumption and costs.",
    multisite: "MULTI-SITE", siteComparison: "Site comparison", noComparableSite: "No comparable site",
    addSitesHint: "Add sites and properties to consolidate indicators.",
    exportProperties: "Properties", exportExpenses: "Expenses", questionAssistant: "Question for the assistant",
    agencyTagline: "Grow and manage your agency.", agencyDescription: "CRM, mandates, prospects and real estate transactions in one workspace.",
    businessTagline: "Control real estate costs.", businessDescription: "A consolidated view of your sites, buildings and commitments.",
    homeTagline: "Understand your housing costs.", homeDescription: "Centralize your properties, expenses and housing budget.",
    portalRequests: "Service requests", portalRequestNew: "New request", portalRequestTitle: "Request title",
    portalRequestDescription: "Describe the issue", portalRequestCategory: "Category", portalRequestPriority: "Priority",
    portalRequestProperty: "Related property", portalRequestSubmit: "Submit request", portalRequestEmpty: "No service requests.",
    portalRequestCreated: "Request submitted.", portalRequestStatus: "Status", portalRequestUpdate: "Update",
    portalRequestOwnerIntro: "Track requests reported by tenants.", portalRequestTenantIntro: "Report an issue to your property manager.",
    requestCategoryMaintenance: "Maintenance", requestCategoryPlumbing: "Plumbing", requestCategoryElectrical: "Electrical",
    requestCategoryHeating: "Heating", requestCategoryWaterDamage: "Water damage", requestCategoryAccess: "Access", requestCategoryOther: "Other"
  },
  nl: {
    dashboard: "Dashboard", properties: "Vastgoed", expenses: "Uitgaven", contracts: "Contracten",
    recommendations: "Aanbevelingen", alerts: "Meldingen", analysis: "Analyse", exports: "Exports",
    settings: "Instellingen", logout: "Afmelden", workspace: "BEHEERCENTRUM", overview: "Overzicht",
    language: "FR", sites: "Locaties", members: "Leden", documents: "Documenten", maintenance: "Onderhoud",
    loans: "Leningen", leases: "Verhuurbeheer", businessCosts: "Activiteitskosten", subscription: "Abonnement",
    selectProduct: "Product selecteren", portfolioView: "PORTEFEUILLEWEERGAVE", savedData: "Opgeslagen gegevens",
    allPeriods: "Alle perioden", assets: "actief/actieven", portfolio: "Vastgoedportefeuille",
    portfolioHelp: "Activa, kosten en termijnen opvolgen", addProperty: "Vastgoed toevoegen",
    importData: "Gegevens importeren", viewMap: "Kaart bekijken", apiCheck: "Controleer of de API actief is.",
    loading: "Gegevens laden…", benchmark: "GEANONIMISEERDE BENCHMARK", propertyCost: "Vastgoedkosten per m²",
    noBenchmark: "Benchmark niet beschikbaar", benchmarkReason: "Vijf vergelijkbare organisaties zijn vereist.",
    anonymizedSample: "Geanonimiseerde steekproef", noProperty: "Geen vastgoed geregistreerd",
    addPropertyHint: "Via de API toegevoegde panden verschijnen hier.", propertyComposition: "PORTEFEUILLESAMENSTELLING",
    assetTypes: "Activatypes", noAsset: "Geen actief geregistreerd", addAssetHint: "Voeg vastgoed toe om de portefeuille op te bouwen.",
    occupancyState: "BEZETTINGSSTATUS", availability: "Beschikbaarheid van activa", occupied: "Bezet actief/actieven",
    vacant: "Leeg actief/actieven", openMaintenance: "Openstaand onderhoud", upcoming: "Nabije termijnen",
    login: "Aanmelden", createSpace: "Uw ruimte aanmaken", secureSpace: "Ga naar uw beveiligde vastgoedruimte.",
    createDemo: "Maak een account en een demo-organisatie aan.", signIn: "Aanmelden",
    createAccount: "Account aanmaken", alreadyAccount: "Ik heb al een account", askAssistant: "Vraag aan de assistent",
    comparators: "Vergelijkers", scenario: "Scenarioplanner", publicTagline: "Publiek vastgoed beheren.", publicDescription: "Inventaris, uitgaven en optimalisatie van openbare gebouwen.",
    businessTagline: "Vastgoedkosten beheersen.", businessDescription: "Een geconsolideerd overzicht van locaties, gebouwen en verplichtingen.",
    homeTagline: "Uw woonkosten begrijpen.", homeDescription: "Centraliseer vastgoed, uitgaven en uw woonbudget."
  },
  de: {
    dashboard: "Dashboard", properties: "Immobilien", expenses: "Ausgaben", contracts: "Verträge",
    recommendations: "Empfehlungen", alerts: "Warnungen", analysis: "Analyse", exports: "Exporte",
    settings: "Einstellungen", logout: "Abmelden", workspace: "STEUERUNGSZENTRUM", overview: "Übersicht",
    language: "FR", sites: "Standorte", members: "Mitglieder", documents: "Dokumente", maintenance: "Wartung",
    loans: "Kredite", leases: "Mietverwaltung", businessCosts: "Aktivitätskosten", subscription: "Abonnement",
    selectProduct: "Produkt auswählen", portfolioView: "PORTFOLIOANSICHT", savedData: "Gespeicherte Daten",
    allPeriods: "Alle Zeiträume", assets: "Asset(s)", portfolio: "Immobilienportfolio",
    portfolioHelp: "Assets, Kosten und Fristen verfolgen", addProperty: "Immobilie hinzufügen",
    importData: "Daten importieren", viewMap: "Karte anzeigen", apiCheck: "Prüfen Sie, ob die API läuft.",
    loading: "Daten werden geladen…", benchmark: "ANONYMISIERTES BENCHMARKING", propertyCost: "Immobilienkosten pro m²",
    noBenchmark: "Benchmark nicht verfügbar", benchmarkReason: "Fünf vergleichbare Organisationen sind erforderlich.",
    anonymizedSample: "Anonymisierte Stichprobe", noProperty: "Keine Immobilie erfasst",
    addPropertyHint: "Über die API hinzugefügte Immobilien erscheinen hier.", propertyComposition: "PORTFOLIOZUSAMMENSETZUNG",
    assetTypes: "Asset-Typen", noAsset: "Kein Asset erfasst", addAssetHint: "Fügen Sie eine Immobilie hinzu, um das Portfolio aufzubauen.",
    occupancyState: "BELEGUNGSSTATUS", availability: "Asset-Verfügbarkeit", occupied: "Belegte(s) Asset(s)",
    vacant: "Leerstehende(s) Asset(s)", openMaintenance: "Offene Wartung", upcoming: "Nächste Frist(en)",
    login: "Anmeldung", createSpace: "Arbeitsbereich erstellen", secureSpace: "Greifen Sie auf Ihren sicheren Immobilienbereich zu.",
    createDemo: "Erstellen Sie ein Konto und eine Demo-Organisation.", signIn: "Anmelden",
    createAccount: "Konto erstellen", alreadyAccount: "Ich habe bereits ein Konto", askAssistant: "Assistent fragen",
    comparators: "Vergleiche", scenario: "Szenarioplaner", publicTagline: "Öffentliche Immobilien steuern.", publicDescription: "Inventar, Ausgaben und Optimierung öffentlicher Gebäude.",
    businessTagline: "Immobilienkosten beherrschen.", businessDescription: "Eine konsolidierte Sicht auf Standorte, Gebäude und Verpflichtungen.",
    homeTagline: "Wohnkosten verstehen.", homeDescription: "Immobilien, Ausgaben und Wohnbudget zentral verwalten."
  },
  es: {
    dashboard: "Panel", properties: "Inmuebles", expenses: "Gastos", contracts: "Contratos",
    recommendations: "Recomendaciones", alerts: "Alertas", analysis: "Análisis", exports: "Exportaciones",
    settings: "Configuración", logout: "Cerrar sesión", workspace: "CENTRO DE CONTROL", overview: "Resumen",
    language: "FR", sites: "Ubicaciones", members: "Miembros", documents: "Documentos", maintenance: "Mantenimiento",
    loans: "Préstamos", leases: "Gestión de alquileres", businessCosts: "Costes de actividad", subscription: "Suscripción",
    selectProduct: "Seleccionar un producto", portfolioView: "VISTA DE CARTERA", savedData: "Datos registrados",
    allPeriods: "Todos los periodos", assets: "activo(s)", portfolio: "Cartera inmobiliaria",
    portfolioHelp: "Seguimiento de activos, costes y vencimientos", addProperty: "Añadir un inmueble",
    importData: "Importar datos", viewMap: "Ver el mapa", apiCheck: "Compruebe que la API está activa.",
    loading: "Cargando datos…", benchmark: "REFERENCIA ANONIMIZADA", propertyCost: "Coste inmobiliario por m²",
    noBenchmark: "Referencia no disponible", benchmarkReason: "Se necesitan cinco organizaciones comparables.",
    anonymizedSample: "Muestra anonimizada", noProperty: "No hay inmuebles registrados",
    addPropertyHint: "Los inmuebles añadidos mediante la API aparecerán aquí.", propertyComposition: "COMPOSICIÓN DE LA CARTERA",
    assetTypes: "Tipología de activos", noAsset: "No hay activos registrados", addAssetHint: "Añada un inmueble para crear la cartera.",
    occupancyState: "ESTADO DE OCUPACIÓN", availability: "Disponibilidad de activos", occupied: "Activo(s) ocupado(s)",
    vacant: "Activo(s) vacío(s)", openMaintenance: "Mantenimiento abierto", upcoming: "Próximo(s) vencimiento(s)",
    login: "Iniciar sesión", createSpace: "Crear su espacio", secureSpace: "Acceda a su espacio inmobiliario seguro.",
    createDemo: "Cree una cuenta y una organización de demostración.", signIn: "Iniciar sesión",
    createAccount: "Crear cuenta", alreadyAccount: "Ya tengo una cuenta", askAssistant: "Preguntar al asistente",
    comparators: "Comparadores", scenario: "Simulador", publicTagline: "Gestionar el patrimonio público.", publicDescription: "Inventario, gastos y optimización de edificios públicos.",
    businessTagline: "Controlar los costes inmobiliarios.", businessDescription: "Una visión consolidada de sus sedes, edificios y compromisos.",
    homeTagline: "Comprender el coste de la vivienda.", homeDescription: "Centralice sus inmuebles, gastos y presupuesto de vivienda."
  },
  it: {
    dashboard: "Dashboard", properties: "Immobili", expenses: "Spese", contracts: "Contratti",
    recommendations: "Raccomandazioni", alerts: "Avvisi", analysis: "Analisi", exports: "Esportazioni",
    settings: "Impostazioni", logout: "Disconnetti", workspace: "CENTRO DI CONTROLLO", overview: "Panoramica",
    language: "FR", sites: "Sedi", members: "Membri", documents: "Documenti", maintenance: "Manutenzione",
    loans: "Prestiti", leases: "Gestione affitti", businessCosts: "Costi attività", subscription: "Abbonamento",
    selectProduct: "Seleziona un prodotto", portfolioView: "VISTA PORTAFOGLIO", savedData: "Dati registrati",
    allPeriods: "Tutti i periodi", assets: "bene/i", portfolio: "Portafoglio immobiliare",
    portfolioHelp: "Monitoraggio di beni, costi e scadenze", addProperty: "Aggiungi immobile",
    importData: "Importa dati", viewMap: "Vedi mappa", apiCheck: "Verifica che l’API sia attiva.",
    loading: "Caricamento dati…", benchmark: "BENCHMARK ANONIMIZZATO", propertyCost: "Costo immobiliare per m²",
    noBenchmark: "Benchmark non disponibile", benchmarkReason: "Sono necessarie cinque organizzazioni comparabili.",
    anonymizedSample: "Campione anonimizzato", noProperty: "Nessun immobile registrato",
    addPropertyHint: "Gli immobili aggiunti tramite API appariranno qui.", propertyComposition: "COMPOSIZIONE DEL PORTAFOGLIO",
    assetTypes: "Tipologie di beni", noAsset: "Nessun bene registrato", addAssetHint: "Aggiungi un immobile per creare il portafoglio.",
    occupancyState: "STATO DI OCCUPAZIONE", availability: "Disponibilità dei beni", occupied: "Bene/i occupato/i",
    vacant: "Bene/i non occupato/i", openMaintenance: "Manutenzione aperta", upcoming: "Prossime scadenze",
    login: "Accesso", createSpace: "Crea il tuo spazio", secureSpace: "Accedi al tuo spazio immobiliare sicuro.",
    createDemo: "Crea un account e un’organizzazione demo.", signIn: "Accedi",
    createAccount: "Crea account", alreadyAccount: "Ho già un account", askAssistant: "Chiedi all’assistente",
    comparators: "Comparatori", scenario: "Simulatore", publicTagline: "Gestire il patrimonio pubblico.", publicDescription: "Inventario, spese e ottimizzazione degli edifici pubblici.",
    businessTagline: "Controllare i costi immobiliari.", businessDescription: "Una visione consolidata di sedi, edifici e impegni.",
    homeTagline: "Capire il costo della casa.", homeDescription: "Centralizza immobili, spese e budget abitativo."
  },
  pt: {
    dashboard: "Painel", properties: "Imóveis", expenses: "Despesas", contracts: "Contratos",
    recommendations: "Recomendações", alerts: "Alertas", analysis: "Análise", exports: "Exportações",
    settings: "Definições", logout: "Terminar sessão", workspace: "CENTRO DE CONTROLO", overview: "Visão geral",
    language: "FR", sites: "Locais", members: "Membros", documents: "Documentos", maintenance: "Manutenção",
    loans: "Créditos", leases: "Gestão de arrendamento", businessCosts: "Custos de atividade", subscription: "Subscrição",
    selectProduct: "Selecionar um produto", portfolioView: "VISTA DA CARTEIRA", savedData: "Dados registados",
    allPeriods: "Todos os períodos", assets: "ativo(s)", portfolio: "Carteira imobiliária",
    portfolioHelp: "Acompanhar ativos, custos e prazos", addProperty: "Adicionar imóvel",
    importData: "Importar dados", viewMap: "Ver mapa", apiCheck: "Verifique se a API está em execução.",
    loading: "A carregar dados…", benchmark: "BENCHMARK ANONIMIZADO", propertyCost: "Custo imobiliário por m²",
    noBenchmark: "Benchmark indisponível", benchmarkReason: "São necessárias cinco organizações comparáveis.",
    anonymizedSample: "Amostra anonimizada", noProperty: "Nenhum imóvel registado",
    addPropertyHint: "Os imóveis adicionados através da API aparecerão aqui.", propertyComposition: "COMPOSIÇÃO DA CARTEIRA",
    assetTypes: "Tipos de ativos", noAsset: "Nenhum ativo registado", addAssetHint: "Adicione um imóvel para criar a carteira.",
    occupancyState: "ESTADO DE OCUPAÇÃO", availability: "Disponibilidade dos ativos", occupied: "Ativo(s) ocupado(s)",
    vacant: "Ativo(s) vago(s)", openMaintenance: "Manutenção em aberto", upcoming: "Próximo(s) prazo(s)",
    login: "Iniciar sessão", createSpace: "Criar o seu espaço", secureSpace: "Aceda ao seu espaço imobiliário seguro.",
    createDemo: "Crie uma conta e uma organização de demonstração.", signIn: "Iniciar sessão",
    createAccount: "Criar conta", alreadyAccount: "Já tenho uma conta", askAssistant: "Perguntar ao assistente",
    comparators: "Comparadores", scenario: "Simulador", publicTagline: "Gerir o património público.", publicDescription: "Inventário, despesas e otimização de edifícios públicos.",
    businessTagline: "Controlar os custos imobiliários.", businessDescription: "Uma visão consolidada dos seus locais, edifícios e compromissos.",
    homeTagline: "Compreender o custo da habitação.", homeDescription: "Centralize imóveis, despesas e o seu orçamento habitacional."
  }
};
const copy: Record<Brand, { name: string; taglineKey: string; descriptionKey: string }> = {
  PUBLIC: {
    name: "IMMO-PILOT PUBLIC",
    taglineKey: "publicTagline",
    descriptionKey: "publicDescription"
  },
  BUSINESS: {
    name: "IMMO-PILOT BUSINESS",
    taglineKey: "businessTagline",
    descriptionKey: "businessDescription"
  },
  HOME: {
    name: "IMMO-PILOT HOME",
    taglineKey: "homeTagline",
    descriptionKey: "homeDescription"
  },
  AGENCY: {
    name: "IMMO-PILOT AGENCY",
    taglineKey: "agencyTagline",
    descriptionKey: "agencyDescription"
  }
};

export function App() {
  const [authUser, setAuthUser] = useState<SupabaseUser | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [token, setToken] = useState("");
  const [organizationId, setOrganizationId] = useState(() => localStorage.getItem("immopilot_organization") || "");
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [organizationResolved, setOrganizationResolved] = useState(false);
  const [resolvedOrganizationId, setResolvedOrganizationId] = useState("");
  const userEmail = authUser?.email || "";
  const [language, setLanguage] = useState<Language>(() => (localStorage.getItem("immopilot_language") as Language) || "fr");
  const [currency, setCurrency] = useState(() => localStorage.getItem("immopilot_currency") || "EUR");
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [brand, setBrand] = useState<Brand>("BUSINESS");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [homeBudget, setHomeBudget] = useState<HomeBudget | null>(null);
  const [energySummary, setEnergySummary] = useState<EnergySummary[]>([]);
  const [expenseForecast, setExpenseForecast] = useState<ExpenseForecast | null>(null);
  const [executiveReport, setExecutiveReport] = useState<ExecutiveReport | null>(null);
  const [benchmark, setBenchmark] = useState<Benchmark | null>(null);
  const [siteDashboard, setSiteDashboard] = useState<SiteDashboardRow[]>([]);
  const [maintenance, setMaintenance] = useState<Maintenance[]>([]);
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [sites, setSites] = useState<Site[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [loans, setLoans] = useState<Loan[]>([]);
  const [leases, setLeases] = useState<Lease[]>([]);
  const [subscription, setSubscription] = useState<Subscription | null>(null);
  const [stripePlans, setStripePlans] = useState<StripePlan[]>([]);
  const [entitlements, setEntitlements] = useState<Entitlements | null>(null);
  const [billingLoadingPlan, setBillingLoadingPlan] = useState("");
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [complianceReadiness, setComplianceReadiness] = useState<ComplianceReadiness | null>(null);
  const [agencyContacts, setAgencyContacts] = useState<AgencyContact[]>([]);
  const [agencyOpportunities, setAgencyOpportunities] = useState<AgencyOpportunity[]>([]);
  const [agencyMandates, setAgencyMandates] = useState<AgencyMandate[]>([]);
  const [agencyTasks, setAgencyTasks] = useState<AgencyTask[]>([]);
  const [agencyDashboard, setAgencyDashboard] = useState<AgencyDashboard | null>(null);
  const [agencyAnalytics, setAgencyAnalytics] = useState<AgencyAnalytics | null>(null);
  const [agencyActionPlan, setAgencyActionPlan] = useState<AgencyActionPlan | null>(null);
  const [portalOverview, setPortalOverview] = useState<PortalOverviewWithRole | null>(null);
  const [portalRequests, setPortalRequests] = useState<ServiceRequest[]>([]);
  const [stakeholderInteractions, setStakeholderInteractions] = useState<StakeholderInteraction[]>([]);
  const [newPortalRequest, setNewPortalRequest] = useState<{
    property_id: string;
    category: ServiceRequestCategory;
    priority: ServiceRequestPriority;
    title: string;
    description: string;
  }>({ property_id: "", category: "maintenance", priority: "normal", title: "", description: "" });
  const [newAgencyContact, setNewAgencyContact] = useState({ full_name: "", email: "", phone: "", contact_type: "prospect", source: "" });
  const [newAgencyOpportunity, setNewAgencyOpportunity] = useState({ title: "", contact_id: "", property_id: "", stage: "lead", amount: "" });
  const [newAgencyMandate, setNewAgencyMandate] = useState({ property_id: "", contact_id: "", mandate_type: "simple", status: "draft", reference: "" });
  const [newAgencyTask, setNewAgencyTask] = useState({ title: "", contact_id: "", opportunity_id: "", mandate_id: "", task_type: "follow_up", priority: "normal", due_date: "" });
  const [businessCosts, setBusinessCosts] = useState<BusinessCost[]>([]);
  const [businessCostSummary, setBusinessCostSummary] = useState<BusinessCostSummary | null>(null);
  const [properties, setProperties] = useState<Property[]>([]);
  const [mapPropertyId, setMapPropertyId] = useState<number | null>(null);
  const [propertySearch, setPropertySearch] = useState("");
  const [propertyStatusFilter, setPropertyStatusFilter] = useState("all");
  const [propertyTypeFilter, setPropertyTypeFilter] = useState("all");
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [recommendationSearch, setRecommendationSearch] = useState("");
  const [recommendationStatusFilter, setRecommendationStatusFilter] = useState("active");
  const [recommendationConfidenceFilter, setRecommendationConfidenceFilter] = useState("all");
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [section, setSection] = useState("dashboard");
  const [newProperty, setNewProperty] = useState({ name: "", city: "", surface_m2: "", property_type: "Bureau" });
  const [editingProperty, setEditingProperty] = useState<PropertyEditForm | null>(null);
  const [editingPropertyId, setEditingPropertyId] = useState<number | null>(null);
  const [newExpense, setNewExpense] = useState({ property_id: "", category: "Énergie", amount: "", amount_excl_tax: "", expense_date: new Date().toISOString().slice(0, 10), payment_date: "", status: "planned" as Expense["status"] });
  const [expensePropertyFilter, setExpensePropertyFilter] = useState("all");
  const [expenseCategoryFilter, setExpenseCategoryFilter] = useState("all");
  const [expenseStatusFilter, setExpenseStatusFilter] = useState("all");
  const [expenseDateFilter, setExpenseDateFilter] = useState("");
  const [editingExpense, setEditingExpense] = useState<Expense | null>(null);
  const [contractStatusFilter, setContractStatusFilter] = useState("all");
  const [contractExpiryFilter, setContractExpiryFilter] = useState("all");
  const [newContract, setNewContract] = useState({ property_id: "", contract_type: "Maintenance", supplier: "", reference: "", start_date: new Date().toISOString().slice(0, 10), end_date: "", amount: "", payment_frequency: "monthly", notice_days: "30", status: "active" as Contract["status"] });
  const [editingContract, setEditingContract] = useState<Contract | null>(null);
  const [newSite, setNewSite] = useState({ name: "", code: "", site_type: "site" });
  const [siteSearch, setSiteSearch] = useState("");
  const [siteTypeFilter, setSiteTypeFilter] = useState("all");
  const [editingSite, setEditingSite] = useState<Site | null>(null);
  const [newMember, setNewMember] = useState({ email: "", role: "collaborateur" });
  const [newMaintenance, setNewMaintenance] = useState({ property_id: "", assigned_user_id: "", title: "", due_date: "", estimated_cost: "" });
  const [newStakeholderInteraction, setNewStakeholderInteraction] = useState({ property_id: "", stakeholder_type: "tenant" as StakeholderInteraction["stakeholder_type"], stakeholder_name: "", contact_email: "", channel: "email", direction: "outbound" as StakeholderInteraction["direction"], subject: "", message: "", status: "open" as StakeholderInteraction["status"], next_action_date: "" });
  const [newLoan, setNewLoan] = useState({ property_id: "", name: "", lender: "", principal: "", outstanding_principal: "", monthly_payment: "", next_payment_date: "" });
  const [newBusinessCost, setNewBusinessCost] = useState({ activity: "", employee_count: "", amount: "", period_start: "", period_end: "" });
  const [businessCostSearch, setBusinessCostSearch] = useState("");
  const [businessCostActivityFilter, setBusinessCostActivityFilter] = useState("all");
  const [businessCostStartFilter, setBusinessCostStartFilter] = useState("");
  const [businessCostEndFilter, setBusinessCostEndFilter] = useState("");
  const [editingBusinessCost, setEditingBusinessCost] = useState<BusinessCost | null>(null);
  const [newLease, setNewLease] = useState({ property_id: "", tenant_name: "", tenant_email: "", monthly_rent: "", start_date: "", end_date: "" });
  const [leasePropertyType, setLeasePropertyType] = useState("");
  const [leaseStatusFilter, setLeaseStatusFilter] = useState("all");
  const [leaseSearch, setLeaseSearch] = useState("");
  const [editingLease, setEditingLease] = useState<Lease | null>(null);
  const [indexationDraft, setIndexationDraft] = useState({ lease_id: "", old_index: "", new_index: "", effective_date: "" });
  const [chargeGeneration, setChargeGeneration] = useState({ period_start: new Date().toISOString().slice(0, 7) + "-01", due_day: "5" });
  const [retentionDays, setRetentionDays] = useState("365");
  const [documentSearch, setDocumentSearch] = useState("");
  const [documentTypeFilter, setDocumentTypeFilter] = useState("all");
  const [documentPropertyFilter, setDocumentPropertyFilter] = useState("all");
  const [documentUploadProperty, setDocumentUploadProperty] = useState("");
  const [scenarioDrafts, setScenarioDrafts] = useState<ScenarioDraft[]>([
    { name: "Rester sur site", reference_cost: "", estimated_cost: "", implementation_cost: "0", transition_cost: "0", analysis_months: "12" },
    { name: "Optimiser ou déménager", reference_cost: "", estimated_cost: "", implementation_cost: "", transition_cost: "", analysis_months: "12" },
  ]);
  const [scenarioResults, setScenarioResults] = useState<ScenarioComparison[]>([]);
  const [insuranceOffers, setInsuranceOffers] = useState<InsuranceOfferDraft[]>([
    { provider: "Offre A", annual_premium: "", deductible: "", expected_claims: "0", coverage_score: "70" },
    { provider: "Offre B", annual_premium: "", deductible: "", expected_claims: "0", coverage_score: "70" },
  ]);
  const [energyOffers, setEnergyOffers] = useState<EnergyOfferDraft[]>([
    { provider: "Fournisseur A", annual_cost: "", setup_cost: "0", renewable_score: "50" },
    { provider: "Fournisseur B", annual_cost: "", setup_cost: "0", renewable_score: "50" },
  ]);
  const [insuranceResults, setInsuranceResults] = useState<ComparatorResult[]>([]);
  const [energyResults, setEnergyResults] = useState<ComparatorResult[]>([]);
  const [importResult, setImportResult] = useState<ImportResult | null>(null);
  const [importPreview, setImportPreview] = useState(true);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [sessionFailed, setSessionFailed] = useState(false);
  const [assistantQuestion, setAssistantQuestion] = useState("Comment réduire mes dépenses immobilières ?");
  const [assistantResponse, setAssistantResponse] = useState<AssistantResponse | null>(null);
  const t = (key: string) => (translations[language][key] || translations.en[key] || key);

  const isAuthenticated = Boolean(authUser);

  async function apiError(response: Response, fallback: string) {
    const requestId = response.headers.get("X-Request-ID");
    try {
      const payload = await response.json() as { detail?: string | { msg?: string }[] };
      if (typeof payload.detail === "string") return requestId ? `${payload.detail} [Réf. ${requestId}]` : payload.detail;
      if (Array.isArray(payload.detail)) {
        const detail = payload.detail.map(item => item.msg || t("invalidData")).join(", ");
        return requestId ? `${detail} [Réf. ${requestId}]` : detail;
      }
    } catch {
      // Keep the HTTP status when the server does not return JSON.
    }

    return `${fallback} (HTTP ${response.status})${requestId ? ` [Réf. ${requestId}]` : ""}.`;
  }

  useEffect(() => {
    if (!supabaseAuthConfigured) {
      setAuthLoading(false);
      setError("Supabase Auth n’est pas configuré. Renseignez VITE_SUPABASE_URL et VITE_SUPABASE_PUBLISHABLE_KEY.");
      return;
    }
    let active = true;
    supabase.auth.getSession()
      .then(({ data }) => { if (active) setAuthUser(data.session?.user || null); })
      .finally(() => { if (active) setAuthLoading(false); });
    const { data: subscription } = supabase.auth.onAuthStateChange((_event, session) => {
      if (active) setAuthUser(session?.user || null);
    });
    return () => {
      active = false;
      subscription.subscription.unsubscribe();
    };
  }, []);

  useEffect(() => {
    if (!authUser) {
      setToken("");
      setSessionFailed(false);
      setOrganizationResolved(false);
      setResolvedOrganizationId("");
      setLoading(false);
      return;
    }
    setLoading(true);
    setSessionFailed(false);
    supabase.auth.getSession()
      .then(async ({ data }) => {
        const accessToken = data.session?.access_token;
        if (!accessToken) throw new Error(t("sessionError"));
        const response = await apiFetch("/api/v1/auth/session", {
          method: "POST",
          headers: bearerHeaders(accessToken),
        });
        if (!response.ok) throw new Error(await apiError(response, t("sessionError")));
        const session = await response.json() as { access_token?: string };
        if (!session.access_token) throw new Error(t("sessionError"));
        setOrganizationResolved(false);
        setResolvedOrganizationId("");
        setToken(session.access_token);
      })
      .catch(error => {
        setToken("");
        setSessionFailed(true);
        setOrganizationResolved(false);
        setResolvedOrganizationId("");
        setLoading(false);
        setError(error instanceof Error ? error.message : t("sessionError"));
      });
  }, [authUser]);

  useEffect(() => {
    if (!token) return;
    setOrganizationResolved(false);
    setResolvedOrganizationId("");
    setLoading(true);
    setPortalOverview(null);
    setPortalRequests([]);
    let active = true;
    const headers = { Authorization: `Bearer ${token}` };
    apiFetch("/api/v1/organizations", { headers })
      .then(async response => response.ok ? response.json() : Promise.reject(new Error(await apiError(response, t("organizationLoadError")))))
      .then((organizations: Organization[]) => {
        if (!active) return;
        if (!organizations.length) throw new Error(t("noOrganization"));
        setOrganizations(organizations);
        const selected = organizations.find(item => String(item.id) === organizationId) || organizations[0];
        const selectedId = String(selected.id);
        localStorage.setItem("immopilot_organization", selectedId);
        if (selectedId !== organizationId) setOrganizationId(selectedId);
        if (selected.brand !== brand) setBrand(selected.brand);
        setResolvedOrganizationId(selectedId);
        setOrganizationResolved(true);
      })
      .catch(e => {
        if (!active) return;
        setOrganizationResolved(false);
        setResolvedOrganizationId("");
        setLoading(false);
        setError(e.message);
      });
    return () => { active = false; };
  }, [token, organizationId]);

  async function askAssistant(event: FormEvent) {
    event.preventDefault();
    if (!assistantQuestion.trim()) return;
    const response = await apiFetch(`/api/v1/assistant?question=${encodeURIComponent(assistantQuestion)}`, {
      headers: bearerHeaders(token, organizationId),
    });
    if (!response.ok) { setError(await apiError(response, t("assistantUnavailable"))); return; }
    setAssistantResponse(await response.json() as AssistantResponse);
  }

  async function createAgencyRecord(path: string, payload: object) {
    const response = await apiFetch(`/api/v1/agency/${path}`, {
      method: "POST",
      headers: { ...bearerHeaders(token, organizationId), "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) { setError(await apiError(response, t("dataLoadError"))); return null; }
    return response.json();
  }

  async function addAgencyContact(event: FormEvent) {
    event.preventDefault();
    const created = await createAgencyRecord("contacts", newAgencyContact);
    if (created) { setAgencyContacts(items => [...items, created as AgencyContact]); setNewAgencyContact({ full_name: "", email: "", phone: "", contact_type: "prospect", source: "" }); }
  }

  async function addAgencyOpportunity(event: FormEvent) {
    event.preventDefault();
    const created = await createAgencyRecord("opportunities", {
      ...newAgencyOpportunity,
      contact_id: newAgencyOpportunity.contact_id ? Number(newAgencyOpportunity.contact_id) : null,
      property_id: newAgencyOpportunity.property_id ? Number(newAgencyOpportunity.property_id) : null,
      amount: newAgencyOpportunity.amount ? Number(newAgencyOpportunity.amount) : null,
    });
    if (created) { setAgencyOpportunities(items => [...items, created as AgencyOpportunity]); setNewAgencyOpportunity({ title: "", contact_id: "", property_id: "", stage: "lead", amount: "" }); }
  }

  async function addAgencyMandate(event: FormEvent) {
    event.preventDefault();
    const created = await createAgencyRecord("mandates", {
      ...newAgencyMandate,
      property_id: Number(newAgencyMandate.property_id),
      contact_id: newAgencyMandate.contact_id ? Number(newAgencyMandate.contact_id) : null,
    });
    if (created) { setAgencyMandates(items => [...items, created as AgencyMandate]); setNewAgencyMandate({ property_id: "", contact_id: "", mandate_type: "simple", status: "draft", reference: "" }); }
  }

  async function addAgencyTask(event: FormEvent) {
    event.preventDefault();
    const created = await createAgencyRecord("tasks", {
      ...newAgencyTask,
      contact_id: newAgencyTask.contact_id ? Number(newAgencyTask.contact_id) : null,
      opportunity_id: newAgencyTask.opportunity_id ? Number(newAgencyTask.opportunity_id) : null,
      mandate_id: newAgencyTask.mandate_id ? Number(newAgencyTask.mandate_id) : null,
      due_date: newAgencyTask.due_date || null,
    });
    if (created) { setAgencyTasks(items => [...items, created as AgencyTask]); setNewAgencyTask({ title: "", contact_id: "", opportunity_id: "", mandate_id: "", task_type: "follow_up", priority: "normal", due_date: "" }); }
  }

  useEffect(() => {
    if (!token || !organizationId || !organizationResolved || resolvedOrganizationId !== organizationId) return;
    const selectedOrganization = organizations.find(item => String(item.id) === organizationId);
    if (!selectedOrganization || selectedOrganization.brand !== brand) return;
    let active = true;
    const headers = { Authorization: `Bearer ${token}`, "X-Organization-ID": organizationId };
    const fetchJSON = async <T,>(url: string): Promise<T> => {
      const response = await apiFetch(url, { headers });
      if (response.status === 401) throw new Error("SESSION_EXPIRED");
      if (!response.ok) {
        const detail = await apiError(response, t("dataLoadError"));
        throw new Error(`${detail} [${response.status}]`);
      }
      return response.json() as Promise<T>;
    };
    setLoading(true);
    setError("");
    const requests = [
      fetchJSON<Summary>(`${API}/api/v1/dashboard/summary?brand=${brand}&currency=${currency}`),
      fetchJSON<Property[]>(`${API}/api/v1/properties?brand=${brand}`),
      fetchJSON<Contract[]>(`${API}/api/v1/contracts?status=active`),
      fetchJSON<Recommendation[]>(`${API}/api/v1/recommendations?brand=${brand}`),
      fetchJSON<Alert[]>(`${API}/api/v1/alerts`)
      ,fetchJSON<HomeBudget>(`${API}/api/v1/home/budget?currency=${currency}`)
      ,fetchJSON<EnergySummary[]>(`${API}/api/v1/dashboard/energy?brand=${brand}&currency=${currency}`)
      ,fetchJSON<ExpenseForecast>(`${API}/api/v1/dashboard/forecast?brand=${brand}&currency=${currency}&horizon_months=3`)
      ,fetchJSON<ExecutiveReport>(`${API}/api/v1/dashboard/executive-report?brand=${brand}&currency=${currency}`)
      ,fetchJSON<Benchmark>(`${API}/api/v1/benchmarks/costs?brand=${brand}`)
      ,fetchJSON<SiteDashboardRow[]>(`${API}/api/v1/dashboard/sites?brand=${brand}&currency=${currency}`)
    ];
    const requestLabels = [
      "tableau de bord", "biens", "contrats", "recommandations", "alertes",
      "budget", "énergie", "prévisions", "rapport exécutif", "benchmark", "sites",
    ];
    Promise.allSettled(requests).then(results => {
      if (!active) return;
      const sessionExpired = results.some(result => result.status === "rejected" && result.reason instanceof Error && result.reason.message === "SESSION_EXPIRED");
      if (sessionExpired) {
        localStorage.removeItem("immopilot_token");
        localStorage.removeItem("immopilot_organization");
        localStorage.removeItem("immopilot_email");
        setToken("");
        setOrganizationId("");
        setError("");
        return;
      }
      const value = <T,>(index: number): T | undefined => {
        const result = results[index];
        return result.status === "fulfilled" ? result.value as T : undefined;
      };
      const s = value<Summary>(0);
      const p = value<Property[]>(1);
      const c = value<Contract[]>(2);
      const r = value<Recommendation[]>(3);
      const a = value<Alert[]>(4);
      const b = value<HomeBudget>(5);
      const e = value<EnergySummary[]>(6);
      const f = value<ExpenseForecast>(7);
      const er = value<ExecutiveReport>(8);
      const benchmarkResult = value<Benchmark>(9);
      const sd = value<SiteDashboardRow[]>(10);
      if (s) setSummary(s);
      if (p) setProperties(p);
      if (c) setContracts(c);
      if (r) setRecommendations(r);
      if (a) setAlerts(a);
      if (b) setHomeBudget(b);
      if (e) setEnergySummary(e);
      if (f) setExpenseForecast(f);
      if (er) setExecutiveReport(er);
      if (benchmarkResult) setBenchmark(benchmarkResult);
      if (sd) setSiteDashboard(sd);
      const failedLabels = results
        .map((result, index) => result.status === "rejected" ? requestLabels[index] : null)
        .filter((label): label is string => Boolean(label));
      if (failedLabels.length > 0) setError(`Chargement partiel : ${failedLabels.join(", ")} indisponible(s). Les autres données restent accessibles.`);
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [brand, currency, token, organizationId, organizationResolved, organizations, resolvedOrganizationId]);

  useEffect(() => {
    if (!token || !organizationId || !organizationResolved || resolvedOrganizationId !== organizationId) return;
    if (section === "dashboard") return;
    const headers = { Authorization: `Bearer ${token}`, "X-Organization-ID": organizationId };
    const requests: Array<Promise<unknown>> = [
      apiFetch("/api/v1/maintenance", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error("maintenance"))),
      apiFetch("/api/v1/expenses", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error("expenses"))),
      apiFetch(`/api/v1/organizations/${organizationId}/sites`, { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error("sites"))),
      apiFetch(`/api/v1/organizations/${organizationId}/members`, { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error("members"))),
      apiFetch("/api/v1/documents", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error("documents"))),
      apiFetch("/api/v1/subscriptions/current", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error("subscription"))),
      apiFetch("/api/v1/billing/plans", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error("plans"))),
    ];
    if (brand === "HOME") {
      requests.push(
        apiFetch("/api/v1/home/loans", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error("loans"))),
        apiFetch("/api/v1/home/leases", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error("leases"))),
      );
    }
    if (brand === "BUSINESS") {
      requests.push(
        apiFetch("/api/v1/business/costs", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error("business-costs"))),
        apiFetch(`/api/v1/business/costs/summary?currency=${currency}`, { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error("business-cost-summary"))),
      );
    }
    Promise.allSettled(requests).then(results => {
      const value = <T,>(index: number) => results[index]?.status === "fulfilled" ? results[index].value as T : undefined;
      const maintenance = value<Maintenance[]>(0);
      const expenses = value<Expense[]>(1);
      const sites = value<Site[]>(2);
      const members = value<Member[]>(3);
      const documents = value<DocumentItem[]>(4);
      const subscription = value<Subscription>(5);
      const plans = value<StripePlan[]>(6);
      if (maintenance) setMaintenance(maintenance);
      if (expenses) setExpenses(expenses);
      if (sites) setSites(sites);
      if (members) setMembers(members);
      if (documents) setDocuments(documents);
      if (subscription) setSubscription(subscription);
      if (plans) setStripePlans(plans);
      if (brand === "HOME") {
        const loans = value<Loan[]>(7);
        const leases = value<Lease[]>(8);
        if (loans) setLoans(loans);
        if (leases) setLeases(leases);
      }
      if (brand === "BUSINESS") {
        const businessCosts = value<BusinessCost[]>(7);
        const businessCostSummary = value<BusinessCostSummary>(8);
        if (businessCosts) setBusinessCosts(businessCosts);
        if (businessCostSummary) setBusinessCostSummary(businessCostSummary);
      }
    });
  }, [brand, currency, organizationId, organizationResolved, resolvedOrganizationId, section, token]);

  useEffect(() => {
    if (!token || !organizationId || !organizationResolved || resolvedOrganizationId !== organizationId || brand !== "BUSINESS") return;
    let active = true;
    const params = new URLSearchParams({ currency });
    if (businessCostActivityFilter !== "all") params.set("activity", businessCostActivityFilter);
    if (businessCostStartFilter) params.set("start_date", businessCostStartFilter);
    if (businessCostEndFilter) params.set("end_date", businessCostEndFilter);
    apiFetch(`/api/v1/business/costs/summary?${params.toString()}`, { headers: bearerHeaders(token, organizationId) })
      .then(response => response.ok ? response.json() as Promise<BusinessCostSummary> : Promise.reject(new Error(t("dataLoadError"))))
      .then(payload => { if (active) setBusinessCostSummary(payload); })
      .catch(error => { if (active) setError(error instanceof Error ? error.message : t("dataLoadError")); });
    return () => { active = false; };
  }, [brand, businessCostActivityFilter, businessCostEndFilter, businessCostStartFilter, currency, organizationId, organizationResolved, resolvedOrganizationId, token]);

  useEffect(() => {
    if (!token || !organizationId || !organizationResolved || resolvedOrganizationId !== organizationId) return;
    apiFetch("/api/v1/stakeholder-interactions?limit=100", { headers: bearerHeaders(token, organizationId) })
      .then(response => response.ok ? response.json() as Promise<StakeholderInteraction[]> : Promise.reject(new Error("interactions")))
      .then(setStakeholderInteractions)
      .catch(() => setStakeholderInteractions([]));
  }, [organizationId, organizationResolved, resolvedOrganizationId, token]);

  useEffect(() => {
    if (!token || !organizationId || !organizationResolved || resolvedOrganizationId !== organizationId || brand !== "AGENCY") return;
    let active = true;
    const headers = { Authorization: `Bearer ${token}`, "X-Organization-ID": organizationId };
    Promise.all([
      apiFetch("/api/v1/agency/dashboard", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error(t("dataLoadError")))),
      apiFetch("/api/v1/agency/contacts", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error(t("dataLoadError")))),
      apiFetch("/api/v1/agency/opportunities", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error(t("dataLoadError")))),
      apiFetch("/api/v1/agency/mandates", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error(t("dataLoadError")))),
      apiFetch("/api/v1/agency/tasks?status=open", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error(t("dataLoadError")))),
      apiFetch("/api/v1/analytics/agency", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error(t("dataLoadError")))),
      apiFetch("/api/v1/agency/action-plan", { headers }).then(response => response.ok ? response.json() : Promise.reject(new Error(t("dataLoadError")))),
    ]).then(([dashboard, contacts, opportunities, mandates, tasks, analytics, actionPlan]) => {
      if (!active) return;
      setAgencyDashboard(dashboard as AgencyDashboard);
      setAgencyContacts(contacts as AgencyContact[]);
      setAgencyOpportunities(opportunities as AgencyOpportunity[]);
      setAgencyMandates(mandates as AgencyMandate[]);
      setAgencyTasks(tasks as AgencyTask[]);
      setAgencyAnalytics(analytics as AgencyAnalytics);
      setAgencyActionPlan(actionPlan as AgencyActionPlan);
    }).catch(error => { if (active) setError(error instanceof Error ? error.message : t("dataLoadError")); });
    return () => { active = false; };
  }, [brand, organizationId, organizationResolved, resolvedOrganizationId, token]);

  useEffect(() => {
    if (!token || !organizationId || !organizationResolved || resolvedOrganizationId !== organizationId) return;
    let active = true;
    const headers = { Authorization: `Bearer ${token}`, "X-Organization-ID": organizationId };
    const loadPortal = async () => {
      const ownerResponse = await apiFetch("/api/v1/portals/owner/overview", { headers });
      if (ownerResponse.ok) {
        if (active) setPortalOverview(await ownerResponse.json() as PortalOverviewWithRole);
        return;
      }
      if (![403, 404].includes(ownerResponse.status)) {
        throw new Error(await apiError(ownerResponse, t("dataLoadError")));
      }
      const tenantResponse = await apiFetch("/api/v1/portals/tenant/overview", { headers });
      if (tenantResponse.ok) {
        if (active) setPortalOverview(await tenantResponse.json() as PortalOverviewWithRole);
        return;
      }
      if (tenantResponse.status !== 404) {
        throw new Error(await apiError(tenantResponse, t("dataLoadError")));
      }
      if (active) setPortalOverview(null);
    };
    loadPortal().catch(error => {
      if (active) {
        setPortalOverview(null);
        setError(error instanceof Error ? error.message : t("dataLoadError"));
      }
    });
    return () => { active = false; };
  }, [organizationId, organizationResolved, resolvedOrganizationId, token]);

  useEffect(() => {
    if (!token || !organizationId || !organizationResolved || resolvedOrganizationId !== organizationId || !portalOverview?.role) return;
    let active = true;
    const headers = { Authorization: `Bearer ${token}`, "X-Organization-ID": organizationId };
    const endpoint = portalOverview.role === "owner" ? "staff" : "tenant";
    apiFetch(`/api/v1/portals/${endpoint}/requests`, { headers })
      .then(response => response.ok ? response.json() as Promise<ServiceRequest[]> : Promise.reject(new Error("requests-unavailable")))
      .then(requests => { if (active) setPortalRequests(requests); })
      .catch(() => { if (active) setPortalRequests([]); });
    return () => { active = false; };
  }, [organizationId, organizationResolved, portalOverview?.role, resolvedOrganizationId, token]);

  useEffect(() => {
    if (!token || !organizationId || !organizationResolved || resolvedOrganizationId !== organizationId) return;
    let active = true;
    apiFetch("/api/v1/billing/entitlements", { headers: bearerHeaders(token, organizationId) })
      .then(response => response.ok ? response.json() : Promise.reject(new Error(t("dataLoadError"))))
      .then(payload => { if (active) setEntitlements(payload as Entitlements); })
      .catch(error => setError(error instanceof Error ? error.message : t("dataLoadError")));
    return () => { active = false; };
  }, [organizationId, organizationResolved, resolvedOrganizationId, token]);

  useEffect(() => {
    if (!token || !organizationId || resolvedOrganizationId !== organizationId) return;
    let active = true;
    const headers = { Authorization: `Bearer ${token}`, "X-Organization-ID": organizationId };
    Promise.allSettled([
      apiFetch("/api/v1/operations/readiness", { headers }),
      apiFetch("/api/v1/operations/compliance-readiness", { headers }),
    ]).then(async ([readinessResult, complianceResult]) => {
      if (readinessResult.status === "fulfilled" && readinessResult.value.ok) {
        if (active) setReadiness(await readinessResult.value.json() as Readiness);
      }
      if (complianceResult.status === "fulfilled" && complianceResult.value.ok) {
        if (active) setComplianceReadiness(await complianceResult.value.json() as ComplianceReadiness);
      }
    });
    return () => { active = false; };
  }, [organizationId, resolvedOrganizationId, token]);

  useEffect(() => {
    const availableSections = new Set(["dashboard", "properties", "expenses", "contracts", "sites", "members", "documents", "maintenance", "recommendations", "alerts", "exports", "settings", "subscription", "map", "new-property", "scenarios"]);
    if (brand === "HOME") {
      ["loans", "leases", "comparators", "brand-analysis", "brand-loans"].forEach(item => availableSections.add(item));
    }
    if (brand === "BUSINESS") {
      ["business-costs", "brand-analysis", "brand-maintenance"].forEach(item => availableSections.add(item));
    }
    if (brand === "PUBLIC") {
      ["brand-analysis", "brand-reports"].forEach(item => availableSections.add(item));
    }
    if (brand === "AGENCY") {
      ["agency", "agency-mandates", "agency-tasks"].forEach(item => availableSections.add(item));
    }
    if (!availableSections.has(section)) setSection("dashboard");
  }, [brand, section]);

  async function startOAuth(provider: "google" | "azure") {
    const { error: oauthError } = await supabase.auth.signInWithOAuth({
      provider,
      options: { redirectTo: `${window.location.origin}${import.meta.env.BASE_URL}` },
    });
    if (oauthError) setError(oauthError.message);
  }

  async function authenticateWithPassword(email: string, password: string, mode: "login" | "register", signupBrand: "HOME" | "BUSINESS") {
    setError("");
    const result = mode === "register"
      ? await supabase.auth.signUp({ email, password, options: { emailRedirectTo: `${window.location.origin}${import.meta.env.BASE_URL}`, data: { brand: signupBrand } } })
      : await supabase.auth.signInWithPassword({ email, password });
    if (result.error) {
      setError(result.error.message);
      return;
    }
    if (mode === "register" && !result.data.session) {
      setMessage("Compte créé. Vérifiez votre adresse e-mail avant de vous connecter.");
    }
  }

  async function logout() {
    const currentToken = token;
    if (currentToken) {
      try {
        await apiFetch("/api/v1/auth/logout", {
          method: "POST",
          headers: bearerHeaders(currentToken),
        });
      } catch {
        // Continue local logout when the API is unavailable.
      }
    }
    localStorage.removeItem("immopilot_organization");
    localStorage.removeItem("immopilot_token");
    setToken("");
    setOrganizationId("");
    setOrganizationResolved(false);
    setResolvedOrganizationId("");
    await supabase.auth.signOut();
  }

  async function downloadExport(resource: "properties" | "expenses", extension: "csv" | "xlsx" | "pdf") {
    const response = await apiFetch(`/api/v1/exports/${resource}.${extension}?brand=${brand}`, {
      headers: bearerHeaders(token, organizationId)
    });
    if (!response.ok) { setMessage(t("exportUnavailable")); return; }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${resource}-${brand.toLowerCase()}.${extension}`;
    link.click();
    URL.revokeObjectURL(url);
  }

  function downloadImportTemplate(resource: "properties" | "expenses") {
    const headers = resource === "properties"
      ? "name;brand;property_type;address;city;country;postal_code;surface_m2;status\n"
      : "property_id;category;description;supplier;amount;currency;expense_date;status;recurring\n";
    const blob = new Blob([headers], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `modele-${resource}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  async function exportPersonalData() {
    const response = await apiFetch("/api/v1/auth/me/export", {
      headers: bearerHeaders(token)
    });
    if (!response.ok) { setError(await apiError(response, t("personalExportError"))); return; }
    const blob = new Blob([JSON.stringify(await response.json(), null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "immopilot-donnees-personnelles.json";
    link.click();
    URL.revokeObjectURL(url);
    setMessage(t("personalExportDone"));
  }

  async function erasePersonalData() {
    if (!window.confirm(t("confirmDeleteAccount"))) return;
    const response = await apiFetch("/api/v1/auth/me", {
      method: "DELETE",
      headers: bearerHeaders(token)
    });
    if (!response.ok) { setError(await apiError(response, t("personalDeleteError"))); return; }
    await logout();
  }

  async function addProperty(event: FormEvent) {
    event.preventDefault();
    const response = await apiFetch("/api/v1/properties", {
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      method: "POST",
      body: JSON.stringify({ ...newProperty, brand, surface_m2: Number(newProperty.surface_m2) || 0 })
    });
    if (!response.ok) { setMessage(t("createPropertyError")); return; }
    setNewProperty({ name: "", city: "", surface_m2: "", property_type: "Bureau" });
    setMessage(t("propertyAdded"));
    setSection("properties");
  }

  function openPropertyEditor(property: Property) {
    setEditingPropertyId(property.id);
    setEditingProperty({
      name: property.name,
      brand: property.brand,
      site_id: property.site_id == null ? "" : String(property.site_id),
      property_type: property.property_type,
      address: property.address || "",
      city: property.city || "",
      country: property.country || "FR",
      postal_code: property.postal_code || "",
      surface_unit: property.surface_unit || "m2",
      surface_m2: String(property.surface_m2 ?? 0),
      status: property.status || "occupied",
      ownership_mode: property.ownership_mode || "owned",
      acquisition_date: property.acquisition_date || "",
      estimated_value: property.estimated_value == null ? "" : String(property.estimated_value),
      construction_year: property.construction_year == null ? "" : String(property.construction_year),
      occupant_count: property.occupant_count == null ? "" : String(property.occupant_count),
      notes: property.notes || "",
      archived: property.archived || false,
    });
  }

  function closePropertyEditor() {
    setEditingProperty(null);
    setEditingPropertyId(null);
  }

  async function updateProperty(event: FormEvent) {
    event.preventDefault();
    if (!editingProperty || editingPropertyId === null) return;
    const payload = {
      ...editingProperty,
      site_id: editingProperty.site_id ? Number(editingProperty.site_id) : null,
      surface_m2: Number(editingProperty.surface_m2) || 0,
      estimated_value: editingProperty.estimated_value ? Number(editingProperty.estimated_value) : null,
      construction_year: editingProperty.construction_year ? Number(editingProperty.construction_year) : null,
      occupant_count: editingProperty.occupant_count ? Number(editingProperty.occupant_count) : null,
      acquisition_date: editingProperty.acquisition_date || null,
    };
    const response = await apiFetch(`/api/v1/properties/${editingPropertyId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      setError(await apiError(response, "Impossible de modifier le bien."));
      return;
    }
    const updated = await response.json() as Property;
    setProperties(current => current.map(property => property.id === updated.id ? updated : property));
    closePropertyEditor();
    setMessage("Bien modifié.");
  }

  async function addExpense(event: FormEvent) {
    event.preventDefault();
    const response = await apiFetch("/api/v1/expenses", {
      method: "POST", headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({
        ...newExpense,
        property_id: Number(newExpense.property_id),
        amount: Number(newExpense.amount),
        amount_excl_tax: newExpense.amount_excl_tax ? Number(newExpense.amount_excl_tax) : null,
        payment_date: newExpense.payment_date || null,
      })
    });
    if (!response.ok) { setError(await apiError(response, t("saveExpenseError"))); return; }
    const created = await response.json() as Expense;
    setExpenses(items => [created, ...items]);
    setNewExpense({ property_id: "", category: "Énergie", amount: "", amount_excl_tax: "", expense_date: new Date().toISOString().slice(0, 10), payment_date: "", status: "planned" });
    setMessage(t("expenseSaved"));
    setSection("expenses");
  }

  async function addContract(event: FormEvent) {
    event.preventDefault();
    const response = await apiFetch("/api/v1/contracts", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({
        ...newContract,
        property_id: Number(newContract.property_id),
        amount: Number(newContract.amount) || 0,
        notice_days: Number(newContract.notice_days) || 0,
        end_date: newContract.end_date || null,
      }),
    });
    if (!response.ok) { setError(await apiError(response, t("dataLoadError"))); return; }
    const created = await response.json() as Contract;
    setContracts(items => [...items, created].sort((a, b) => (a.end_date || "9999").localeCompare(b.end_date || "9999")));
    setNewContract({ property_id: "", contract_type: "Maintenance", supplier: "", reference: "", start_date: new Date().toISOString().slice(0, 10), end_date: "", amount: "", payment_frequency: "monthly", notice_days: "30", status: "active" });
    setMessage("Contrat enregistré.");
  }

  async function updateContract(event: FormEvent) {
    event.preventDefault();
    if (!editingContract) return;
    const response = await apiFetch(`/api/v1/contracts/${editingContract.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({
        ...editingContract,
        amount: Number(editingContract.amount) || 0,
        end_date: editingContract.end_date || null,
      }),
    });
    if (!response.ok) { setError(await apiError(response, t("dataLoadError"))); return; }
    const updated = await response.json() as Contract;
    setContracts(items => items.map(item => item.id === updated.id ? updated : item));
    setEditingContract(null);
    setMessage("Contrat mis à jour.");
  }

  async function deleteContract(contract: Contract) {
    if (!window.confirm("Supprimer ce contrat ?")) return;
    const response = await apiFetch(`/api/v1/contracts/${contract.id}`, {
      method: "DELETE",
      headers: bearerHeaders(token, organizationId),
    });
    if (!response.ok) { setError(await apiError(response, t("dataLoadError"))); return; }
    setContracts(items => items.filter(item => item.id !== contract.id));
    setMessage("Contrat supprimé.");
  }

  async function updateExpense(event: FormEvent) {
    event.preventDefault();
    if (!editingExpense) return;
    const response = await apiFetch(`/api/v1/expenses/${editingExpense.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify(editingExpense),
    });
    if (!response.ok) { setError(await apiError(response, t("saveExpenseError"))); return; }
    const updated = await response.json() as Expense;
    setExpenses(items => items.map(item => item.id === updated.id ? updated : item));
    setEditingExpense(null);
    setMessage(t("expenseSaved"));
  }

  async function deleteExpense(expense: Expense) {
    if (!window.confirm(`${t("delete")} ?`)) return;
    const response = await apiFetch(`/api/v1/expenses/${expense.id}`, {
      method: "DELETE",
      headers: bearerHeaders(token, organizationId),
    });
    if (!response.ok) { setError(await apiError(response, t("saveExpenseError"))); return; }
    setExpenses(items => items.filter(item => item.id !== expense.id));
    setMessage(t("delete"));
  }

  async function addSite(event: FormEvent) {
    event.preventDefault();
    const response = await apiFetch(`/api/v1/organizations/${organizationId}/sites`, {
      method: "POST", headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify(newSite)
    });
    if (!response.ok) { setMessage(await apiError(response, t("createSiteError"))); return; }
    setSites([...sites, await response.json() as Site].sort((a, b) => a.name.localeCompare(b.name))); setNewSite({ name: "", code: "", site_type: "site" }); setSection("sites");
  }

  async function updateSite(event: FormEvent) {
    event.preventDefault();
    if (!editingSite) return;
    const response = await apiFetch(`/api/v1/organizations/${organizationId}/sites/${editingSite.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({ name: editingSite.name, code: editingSite.code, site_type: editingSite.site_type, parent_id: editingSite.parent_id }),
    });
    if (!response.ok) { setMessage(await apiError(response, "Impossible de modifier le site.")); return; }
    const updated = await response.json() as Site;
    setSites(items => items.map(item => item.id === updated.id ? updated : item).sort((a, b) => a.name.localeCompare(b.name)));
    setEditingSite(null);
    setMessage("Site mis à jour.");
  }

  async function inviteMember(event: FormEvent) {
    event.preventDefault();
    const response = await apiFetch(`/api/v1/organizations/${organizationId}/members`, {
      method: "POST", headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify(newMember)
    });
    if (!response.ok) { setMessage((await response.json()).detail || t("addMemberError")); return; }
    setMembers([...members, await response.json() as Member]); setNewMember({ email: "", role: "collaborateur" }); setSection("members");
  }

  async function addMaintenance(event: FormEvent) {
    event.preventDefault();
    const response = await apiFetch("/api/v1/maintenance", {
      method: "POST", headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({ ...newMaintenance, property_id: Number(newMaintenance.property_id), assigned_user_id: newMaintenance.assigned_user_id ? Number(newMaintenance.assigned_user_id) : null, estimated_cost: Number(newMaintenance.estimated_cost) || 0, due_date: newMaintenance.due_date || null })
    });
    if (!response.ok) { setMessage(t("createMaintenanceError")); return; }
    setMaintenance([...maintenance, await response.json() as Maintenance]); setNewMaintenance({ property_id: "", assigned_user_id: "", title: "", due_date: "", estimated_cost: "" }); setSection("maintenance");
  }

  async function addStakeholderInteraction(event: FormEvent) {
    event.preventDefault();
    const response = await apiFetch("/api/v1/stakeholder-interactions", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({ ...newStakeholderInteraction, property_id: Number(newStakeholderInteraction.property_id), next_action_date: newStakeholderInteraction.next_action_date || null }),
    });
    if (!response.ok) { setMessage("Impossible d’enregistrer l’interaction."); return; }
    setStakeholderInteractions([await response.json() as StakeholderInteraction, ...stakeholderInteractions]);
    setNewStakeholderInteraction({ property_id: "", stakeholder_type: "tenant", stakeholder_name: "", contact_email: "", channel: "email", direction: "outbound", subject: "", message: "", status: "open", next_action_date: "" });
  }

  async function updateStakeholderInteraction(interaction: StakeholderInteraction, changes: { status?: StakeholderInteraction["status"]; next_action_date?: string | null }) {
    const response = await apiFetch(`/api/v1/stakeholder-interactions/${interaction.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify(changes),
    });
    if (!response.ok) { setMessage("Impossible de mettre à jour l’interaction."); return; }
    const updated = await response.json() as StakeholderInteraction;
    setStakeholderInteractions(items => items.map(item => item.id === updated.id ? updated : item));
  }

  async function addLoan(event: FormEvent) {
    event.preventDefault();
    const principal = Number(newLoan.principal) || 0;
    const response = await apiFetch("/api/v1/home/loans", {
      method: "POST", headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({ ...newLoan, property_id: Number(newLoan.property_id), principal, outstanding_principal: Number(newLoan.outstanding_principal) || principal, monthly_payment: Number(newLoan.monthly_payment) || 0, next_payment_date: newLoan.next_payment_date || null })
    });
    if (!response.ok) { setMessage(t("saveLoanError")); return; }
    setLoans([...loans, await response.json() as Loan]); setNewLoan({ property_id: "", name: "", lender: "", principal: "", outstanding_principal: "", monthly_payment: "", next_payment_date: "" }); setSection("loans");
  }

  async function addBusinessCost(event: FormEvent) {
    event.preventDefault();
    const response = await apiFetch("/api/v1/business/costs", {
      method: "POST", headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({ ...newBusinessCost, employee_count: Number(newBusinessCost.employee_count) || 0, amount: Number(newBusinessCost.amount) || 0 })
    });
    if (!response.ok) { setMessage(await apiError(response, t("saveBusinessCostError"))); return; }
    setBusinessCosts([await response.json() as BusinessCost, ...businessCosts]);
    setNewBusinessCost({ activity: "", employee_count: "", amount: "", period_start: "", period_end: "" });
  }

  async function updateBusinessCost(event: FormEvent) {
    event.preventDefault();
    if (!editingBusinessCost) return;
    const response = await apiFetch(`/api/v1/business/costs/${editingBusinessCost.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({ ...editingBusinessCost, amount: Number(editingBusinessCost.amount), employee_count: Number(editingBusinessCost.employee_count) }),
    });
    if (!response.ok) { setMessage(await apiError(response, t("saveBusinessCostError"))); return; }
    const updated = await response.json() as BusinessCost;
    setBusinessCosts(items => items.map(item => item.id === updated.id ? updated : item));
    setEditingBusinessCost(null);
    setMessage("Coût d’activité mis à jour.");
  }

  async function deleteBusinessCost(cost: BusinessCost) {
    if (!window.confirm("Supprimer ce coût d’activité ?")) return;
    const response = await apiFetch(`/api/v1/business/costs/${cost.id}`, {
      method: "DELETE",
      headers: bearerHeaders(token, organizationId),
    });
    if (!response.ok) { setMessage(await apiError(response, t("saveBusinessCostError"))); return; }
    setBusinessCosts(items => items.filter(item => item.id !== cost.id));
    setMessage("Coût d’activité supprimé.");
  }

  async function addLease(event: FormEvent) {
    event.preventDefault();
    const response = await apiFetch("/api/v1/home/leases", {
      method: "POST", headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({ ...newLease, property_id: Number(newLease.property_id), monthly_rent: Number(newLease.monthly_rent) || 0, end_date: newLease.end_date || null })
    });
    if (!response.ok) { setMessage(await apiError(response, t("saveLeaseError"))); return; }
    setLeases([await response.json() as Lease, ...leases]);
    setNewLease({ property_id: "", tenant_name: "", tenant_email: "", monthly_rent: "", start_date: "", end_date: "" });
    setLeasePropertyType("");
  }

  async function updateLease(event: FormEvent) {
    event.preventDefault();
    if (!editingLease) return;
    const response = await apiFetch(`/api/v1/home/leases/${editingLease.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({ tenant_name: editingLease.tenant_name, tenant_email: editingLease.tenant_email, monthly_rent: Number(editingLease.monthly_rent), start_date: editingLease.start_date, end_date: editingLease.end_date, status: editingLease.status }),
    });
    if (!response.ok) { setMessage(await apiError(response, t("saveLeaseError"))); return; }
    const updated = await response.json() as Lease;
    setLeases(items => items.map(item => item.id === updated.id ? updated : item));
    setEditingLease(null);
    setMessage("Bail mis à jour.");
  }

  async function indexLeaseRent(event: FormEvent) {
    event.preventDefault();
    const lease = leases.find(item => item.id === Number(indexationDraft.lease_id));
    const oldIndex = Number(indexationDraft.old_index);
    const newIndex = Number(indexationDraft.new_index);
    const preview = lease && oldIndex > 0 && newIndex > 0 ? Math.round(lease.monthly_rent * newIndex / oldIndex * 100) / 100 : null;
    if (!lease || preview === null || !window.confirm(`Appliquer l’indexation de ${money.format(lease.monthly_rent)} à ${money.format(preview)} par mois ?`)) return;
    const response = await apiFetch(`/api/v1/rental-ledger/leases/${indexationDraft.lease_id}/indexation?old_index=${encodeURIComponent(indexationDraft.old_index)}&new_index=${encodeURIComponent(indexationDraft.new_index)}&effective_date=${encodeURIComponent(indexationDraft.effective_date)}`, {
      method: "POST",
      headers: bearerHeaders(token, organizationId),
    });
    if (!response.ok) { setMessage(await apiError(response, "Impossible d’appliquer l’indexation.")); return; }
    const result = await response.json() as { lease_id: number; new_monthly_rent: number; disclaimer: string };
    setLeases(items => items.map(item => item.id === result.lease_id && indexationDraft.effective_date <= new Date().toISOString().slice(0, 10) ? { ...item, monthly_rent: result.new_monthly_rent } : item));
    setIndexationDraft({ lease_id: "", old_index: "", new_index: "", effective_date: "" });
    setMessage(`Indexation appliquée : ${money.format(result.new_monthly_rent)}/mois. ${result.disclaimer}`);
  }

  async function generateRentCharges(event: FormEvent) {
    event.preventDefault();
    const response = await apiFetch(`/api/v1/rental-ledger/generate?period_start=${encodeURIComponent(chargeGeneration.period_start)}&due_day=${encodeURIComponent(chargeGeneration.due_day)}`, {
      method: "POST",
      headers: bearerHeaders(token, organizationId),
    });
    if (!response.ok) { setMessage(await apiError(response, "Impossible de générer les appels de loyer.")); return; }
    const result = await response.json() as { created_count: number; skipped_count: number; period_start: string; period_end: string };
    setMessage(`${result.created_count} appel(s) généré(s) pour ${result.period_start} → ${result.period_end} ; ${result.skipped_count} déjà existant(s).`);
  }

  async function deleteLease(lease: Lease) {
    if (!window.confirm("Supprimer ce bail ?")) return;
    const response = await apiFetch(`/api/v1/home/leases/${lease.id}`, { method: "DELETE", headers: bearerHeaders(token, organizationId) });
    if (!response.ok) { setMessage(await apiError(response, t("saveLeaseError"))); return; }
    setLeases(items => items.filter(item => item.id !== lease.id));
    setMessage("Bail supprimé.");
  }

  async function addPortalRequest(event: FormEvent) {
    event.preventDefault();
    const response = await apiFetch("/api/v1/portals/tenant/requests", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({ ...newPortalRequest, property_id: Number(newPortalRequest.property_id) }),
    });
    if (!response.ok) { setError(await apiError(response, t("dataLoadError"))); return; }
    const created = await response.json() as ServiceRequest;
    setPortalRequests(current => [created, ...current]);
    setNewPortalRequest({ property_id: "", category: "maintenance", priority: "normal", title: "", description: "" });
    setMessage(t("portalRequestCreated"));
  }

  async function updatePortalRequestStatus(item: ServiceRequest, status: ServiceRequestStatus) {
    if (status === item.status) return;
    const response = await apiFetch(`/api/v1/portals/staff/requests/${item.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({ status }),
    });
    if (!response.ok) { setError(await apiError(response, t("dataLoadError"))); return; }
    const updated = await response.json() as ServiceRequest;
    setPortalRequests(current => current.map(request => request.id === updated.id ? updated : request));
  }

  async function uploadDocument(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const file = event.currentTarget.elements.namedItem("document") as HTMLInputElement;
    if (!file.files?.[0]) return;
    const body = new FormData(); body.append("file", file.files[0]);
    const query = new URLSearchParams({ retention_days: retentionDays });
    if (documentUploadProperty) query.set("property_id", documentUploadProperty);
    const response = await apiFetch(`/api/v1/documents?${query.toString()}`, { method: "POST", headers: bearerHeaders(token, organizationId), body });
    if (!response.ok) { setMessage(await apiError(response, t("uploadDocumentError"))); return; }
    setDocuments([await response.json() as DocumentItem, ...documents]); setDocumentUploadProperty(""); setSection("documents");
  }

  async function importData(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = form.elements.namedItem("data-file") as HTMLInputElement;
    const resource = (form.elements.namedItem("resource") as HTMLSelectElement).value;
    if (!file.files?.[0]) return;
    const body = new FormData();
    body.append("file", file.files[0]);
    const response = await apiFetch(`/api/v1/imports/${resource}?preview=${importPreview}`, {
      method: "POST",
      headers: bearerHeaders(token, organizationId),
      body,
    });
    if (!response.ok) { setError(await apiError(response, t("importFileError"))); return; }
    const result = await response.json() as ImportResult;
    setImportResult(result);
    setMessage(result.ocr_required ? t("ocrRequired") : `${result.preview ? "Prévisualisation : " : ""}${result.imported_rows} ${t("importSummary")} ${result.rejected_rows} ${t("importSummary")}`);
    setSection("documents");
  }

  async function compareScenarios(event: FormEvent) {
    event.preventDefault();
    const scenarios = scenarioDrafts.map(scenario => ({
      ...scenario,
      reference_cost: scenario.reference_cost.trim() === "" ? NaN : Number(scenario.reference_cost),
      estimated_cost: scenario.estimated_cost.trim() === "" ? NaN : Number(scenario.estimated_cost),
      implementation_cost: scenario.implementation_cost.trim() === "" ? 0 : Number(scenario.implementation_cost),
      transition_cost: scenario.transition_cost.trim() === "" ? 0 : Number(scenario.transition_cost),
      analysis_months: scenario.analysis_months.trim() === "" ? NaN : Number(scenario.analysis_months),
    }));
    if (scenarios.some(scenario => Object.values(scenario).some(value => typeof value === "number" && !Number.isFinite(value)))) {
      setError("Renseignez des montants et un horizon valides pour chaque scénario.");
      return;
    }
    const response = await apiFetch("/api/v1/scenarios/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({
        scenarios,
      }),
    });
    if (!response.ok) { setError(await apiError(response, "Impossible de comparer les scénarios")); return; }
    setScenarioResults(await response.json() as ScenarioComparison[]);
  }

  async function saveScenario(name: string) {
    const scenario = scenarioDrafts.find(item => item.name === name);
    if (!scenario) return;
    const referenceCost = scenario.reference_cost.trim() === "" ? NaN : Number(scenario.reference_cost);
    const estimatedCost = scenario.estimated_cost.trim() === "" ? NaN : Number(scenario.estimated_cost);
    const implementationCost = scenario.implementation_cost.trim() === "" ? 0 : Number(scenario.implementation_cost);
    const transitionCost = scenario.transition_cost.trim() === "" ? 0 : Number(scenario.transition_cost);
    const analysisMonths = scenario.analysis_months.trim() === "" ? NaN : Number(scenario.analysis_months);
    if (![referenceCost, estimatedCost, implementationCost, transitionCost, analysisMonths].every(Number.isFinite)) {
      setError("Renseignez des montants et un horizon valides avant l’enregistrement.");
      return;
    }
    const response = await apiFetch("/api/v1/scenarios", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({
        name: scenario.name,
        reference_cost: referenceCost,
        estimated_cost: estimatedCost,
        implementation_cost: implementationCost,
        transition_cost: transitionCost,
        analysis_months: analysisMonths,
        status: "draft",
      }),
    });
    if (!response.ok) { setError(await apiError(response, "Impossible d’enregistrer le scénario")); return; }
    setMessage(`Scénario « ${name} » enregistré.`);
  }

  async function updateRecommendationStatus(recommendationId: number, status: string) {
    const response = await apiFetch(`/api/v1/recommendations/${recommendationId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({ status }),
    });
    if (!response.ok) { setError(await apiError(response, "Impossible de mettre à jour la recommandation")); return; }
    const updated = await response.json() as Recommendation;
    setRecommendations(current => current.map(item => item.id === updated.id ? updated : item));
    setMessage(`Recommandation marquée « ${status} ».`);
  }

  async function compareOffers(type: "insurance" | "energy", event: FormEvent) {
    event.preventDefault();
    const offers = type === "insurance"
      ? insuranceOffers.map(offer => ({ ...offer, annual_premium: Number(offer.annual_premium) || 0, deductible: Number(offer.deductible) || 0, expected_claims: Number(offer.expected_claims) || 0, coverage_score: Number(offer.coverage_score) || 0 }))
      : energyOffers.map(offer => ({ ...offer, annual_cost: Number(offer.annual_cost) || 0, setup_cost: Number(offer.setup_cost) || 0, renewable_score: Number(offer.renewable_score) || 0 }));
    const response = await apiFetch(`/api/v1/comparators/${type}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify(offers),
    });
    if (!response.ok) { setError(await apiError(response, "Comparaison impossible")); return; }
    const results = await response.json() as ComparatorResult[];
    if (type === "insurance") setInsuranceResults(results); else setEnergyResults(results);
  }

  async function purgeExpiredDocuments() {
    const response = await apiFetch("/api/v1/documents/purge-expired", {
      method: "POST", headers: bearerHeaders(token, organizationId)
    });
    if (!response.ok) { setMessage("Impossible de purger les documents expirés."); return; }
    setMessage("Les documents expirés ont été purgés.");
    setDocuments(documents.filter(document => !document.retention_until || document.retention_until >= new Date().toISOString().slice(0, 10)));
  }

  async function retryDocumentStorageCleanup() {
    const response = await apiFetch("/api/v1/documents/storage-cleanup", {
      method: "POST", headers: bearerHeaders(token, organizationId)
    });
    if (!response.ok) { setMessage("Impossible de relancer le nettoyage documentaire."); return; }
    const result = await response.json() as { processed: number; completed: number; failed: number };
    setMessage(`Nettoyage documentaire : ${result.completed} terminé(s), ${result.failed} en échec.`);
  }

  async function deleteDocument(documentId: number) {
    const response = await apiFetch(`/api/v1/documents/${documentId}`, { method: "DELETE", headers: bearerHeaders(token, organizationId) });
    if (!response.ok) { setMessage("Impossible de supprimer le document."); return; }
    setDocuments(documents.filter(document => document.id !== documentId));
  }

  async function deactivateMember(memberId: number) {
    const response = await apiFetch(`/api/v1/organizations/${organizationId}/members/${memberId}`, { method: "DELETE", headers: bearerHeaders(token, organizationId) });
    if (!response.ok) { setMessage("Impossible de désactiver le membre."); return; }
    setMembers(members.map(member => member.id === memberId ? { ...member, is_active: false } : member));
  }

  async function deactivateSite(siteId: number) {
    const response = await apiFetch(`/api/v1/organizations/${organizationId}/sites/${siteId}`, { method: "DELETE", headers: bearerHeaders(token, organizationId) });
    if (!response.ok) { setMessage("Impossible de désactiver le site."); return; }
    setSites(sites.filter(site => site.id !== siteId));
  }

  async function completeMaintenance(item: Maintenance) {
    const response = await apiFetch(`/api/v1/maintenance/${item.id}`, {
      method: "PATCH", headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({ property_id: item.property_id, title: item.title, status: "completed", priority: item.priority, estimated_cost: item.estimated_cost, currency: item.currency })
    });
    if (!response.ok) { setMessage("Impossible de mettre à jour la maintenance."); return; }
    setMaintenance(maintenance.map(current => current.id === item.id ? { ...current, status: "completed" } : current));
  }

  async function updateSubscription(plan: string) {
    const response = await apiFetch("/api/v1/subscriptions/current", {
      method: "PATCH", headers: { "Content-Type": "application/json", ...bearerHeaders(token, organizationId) },
      body: JSON.stringify({ plan })
    });
    if (!response.ok) { setMessage("Impossible de mettre à jour l’abonnement."); return; }
    setSubscription(await response.json() as Subscription);
  }

  async function startCheckout(priceId: string, planKey = "") {
    if (!priceId) { setMessage("Cette offre n’est pas encore reliée à Stripe."); return; }
    setBillingLoadingPlan(planKey);
    const query = new URLSearchParams({
      price_id: priceId,
      success_url: `${window.location.origin}?billing=success`,
      cancel_url: `${window.location.origin}?billing=cancelled`,
    });
    try {
      const response = await apiFetch(`/api/v1/billing/checkout?${query}`, {
        method: "POST", headers: bearerHeaders(token, organizationId)
      });
      if (!response.ok) { setMessage(await apiError(response, "Impossible d’ouvrir le paiement Stripe.")); return; }
      const result = await response.json() as { url?: string };
      if (!result.url) { setMessage("Stripe n’a pas fourni de lien de paiement."); return; }
      window.location.href = result.url;
    } finally {
      setBillingLoadingPlan("");
    }
  }

  async function deleteOrganization() {
    if (!window.confirm(t("confirmDeleteOrganization"))) return;
    const response = await apiFetch(`/api/v1/organizations/${organizationId}`, {
      method: "DELETE", headers: bearerHeaders(token, organizationId)
    });
    if (!response.ok) { setMessage("Impossible de supprimer l’organisation."); return; }
    await logout();
  }

  function resetPreferences() {
    localStorage.removeItem("immopilot_currency");
    localStorage.removeItem("immopilot_language");
    localStorage.removeItem("immopilot_organization");
    window.location.reload();
  }

  async function downloadDocument(document: DocumentItem) {
    const response = await apiFetch(`/api/v1/documents/${document.id}/download`, {
      headers: bearerHeaders(token, organizationId)
    });
    if (!response.ok) { setMessage("Impossible d’ouvrir le document."); return; }
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      const payload = await response.json() as { url?: string };
      if (payload.url) window.open(payload.url, "_blank");
      return;
    }
    const url = URL.createObjectURL(await response.blob());
    window.open(url, "_blank");
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  }

  const locale = ({ fr: "fr-FR", en: "en-US", nl: "nl-NL", de: "de-DE", es: "es-ES", it: "it-IT", pt: "pt-PT" } as Record<Language, string>)[language];
  const money = useMemo(() => new Intl.NumberFormat(locale, {
    style: "currency", currency, maximumFractionDigits: 0
  }), [currency, locale]);
  const formatDate = (value: string | null) => value ? new Intl.DateTimeFormat(locale).format(new Date(`${value}T00:00:00`)) : "—";
  const brandNav = brand === "PUBLIC"
    ? [["brand-analysis", "▥", "Énergie & occupation"], ["brand-reports", "▤", "Rapports institutionnels"]]
    : brand === "BUSINESS"
      ? [["brand-analysis", "⇄", "Comparaison multisites"], ["brand-maintenance", "⚒", "Maintenance"]]
      : brand === "HOME"
        ? [["brand-analysis", "€", "Budget du logement"], ["brand-loans", "⌁", "Crédits immobiliers"]]
        : [["agency", "◎", "CRM & transactions"], ["agency-mandates", "▣", "Mandats"]];
  const portfolioLabel = brand === "PUBLIC" ? "PARC IMMOBILIER PUBLIC" : brand === "BUSINESS" ? "PORTEFEUILLE IMMOBILIER" : brand === "HOME" ? "PATRIMOINE IMMOBILIER" : "AGENCE IMMOBILIÈRE";
  const propertyCountLabel = brand === "HOME" ? (properties.length === 1 ? "bien" : "biens") : t("assets");
  const propertyTypes = Array.from(new Set(properties.map(property => property.property_type).filter(Boolean)));
  const filteredProperties = properties.filter(property => {
    const query = propertySearch.trim().toLowerCase();
    const matchesSearch = !query || [property.name, property.address, property.city, property.property_type].join(" ").toLowerCase().includes(query);
    const matchesStatus = propertyStatusFilter === "all" || property.status.toLowerCase() === propertyStatusFilter;
    const matchesType = propertyTypeFilter === "all" || property.property_type === propertyTypeFilter;
    return matchesSearch && matchesStatus && matchesType;
  });
  const occupiedCount = properties.filter(property => property.status.toLowerCase() === "occupied" || property.status.toLowerCase() === "occupé").length;
  const vacantCount = properties.filter(property => property.status.toLowerCase() === "vacant" || property.status.toLowerCase() === "vacant").length;
  const guidedActions = useMemo<GuidedAction[]>(() => {
    const actions: GuidedAction[] = [];
    if (properties.length === 0) actions.push({ title: "Créer votre premier bien", detail: "Le portefeuille est vide : commencez par enregistrer un actif.", section: "properties", priority: "high" });
    if (brand === "BUSINESS" && sites.length < 2) actions.push({ title: "Configurer un second site", detail: "Ajoutez au moins deux sites pour activer la comparaison multisite.", section: "sites", priority: "normal" });
    if (!summary?.expense_count) actions.push({ title: "Enregistrer une première dépense", detail: "Ajoutez une charge pour activer les analyses de coûts.", section: "expenses", priority: "normal" });
    if (contracts.length === 0) actions.push({ title: "Ajouter vos contrats", detail: "Les échéances et alertes nécessitent des contrats suivis.", section: "contracts", priority: "normal" });
    if (alerts.length > 0) actions.push({ title: `Traiter ${alerts.length} alerte(s)`, detail: "Des échéances nécessitent votre attention.", section: "alerts", priority: "high" });
    if (brand === "BUSINESS" && maintenance.some(item => item.status !== "completed")) actions.push({ title: "Planifier la maintenance ouverte", detail: "Des interventions sont encore en attente.", section: "maintenance", priority: "high" });
    if (brand === "AGENCY") {
      if (agencyContacts.length === 0) actions.push({ title: "Créer votre premier contact", detail: "Constituez votre base prospects, propriétaires et clients.", section: "agency", priority: "high" });
      if (agencyOpportunities.length === 0) actions.push({ title: "Ouvrir votre premier dossier commercial", detail: "Transformez un contact en opportunité suivie.", section: "agency", priority: "normal" });
      if (agencyMandates.length === 0) actions.push({ title: "Enregistrer votre premier mandat", detail: "Rattachez un propriétaire et un bien à votre activité.", section: "agency-mandates", priority: "normal" });
      if (agencyTasks.length === 0 && agencyOpportunities.length > 0) actions.push({ title: "Planifier la prochaine relance", detail: "Aucune action commerciale n’est planifiée sur vos dossiers.", section: "agency-tasks", priority: "high" });
    }
    if (brand === "HOME" && loans.length === 0) actions.push({ title: "Renseigner vos crédits", detail: "Séparez capital, intérêts et échéances dans votre budget.", section: "loans", priority: "normal" });
    return actions.slice(0, 5);
  }, [alerts, agencyContacts, agencyMandates, agencyOpportunities, agencyTasks, brand, contracts, loans, maintenance, properties, sites.length, summary?.expense_count]);
  const onboardingSteps = useMemo(() => [
    { label: "Organisation configurée", complete: Boolean(organizationId), section: "settings" },
    { label: "Premier bien enregistré", complete: properties.length > 0, section: "properties" },
    ...(brand === "BUSINESS" ? [{ label: "Deux sites configurés", complete: sites.length >= 2, section: "sites" }] : []),
    { label: "Données financières ajoutées", complete: Boolean(summary?.expense_count), section: "expenses" },
    { label: brand === "AGENCY" ? "Premier contact créé" : "Premier contrat ajouté", complete: brand === "AGENCY" ? agencyContacts.length > 0 : contracts.length > 0, section: brand === "AGENCY" ? "agency" : "contracts" },
  ], [agencyContacts.length, brand, contracts.length, organizationId, properties.length, sites.length, summary?.expense_count]);
  const onboardingProgress = Math.round(onboardingSteps.filter(step => step.complete).length / onboardingSteps.length * 100);
  const renderNavItem = (item: string[]) => {
    const [key, icon, label] = item;
    return <button key={key} className={`nav-item ${section === key ? "active" : ""}`} aria-label={label} title={label} aria-current={section === key ? "page" : undefined} onClick={() => setSection(key)}>
      <span className="nav-icon" aria-hidden="true">{icon}</span><span>{label}</span>
    </button>;
  };
  const coreNav = [
    ["dashboard", "◫", t("dashboard")], ["properties", "⌂", t("properties")],
    ["expenses", "▤", t("expenses")], ["contracts", "▧", t("contracts")],
    ["sites", "▦", t("sites")], ["members", "♙", t("members")], ["documents", "▤", t("documents")],
  ];
  const operationsNav = [
    ["maintenance", "⚒", t("maintenance")], ["interactions", "↔", "Interactions"], ["recommendations", "✧", t("recommendations")],
    ["alerts", "!", t("alerts")], ...brandNav, ["exports", "⇩", t("exports")],
  ];
  const activeSectionLabel = [...coreNav, ...operationsNav].find(([key]) => key === section)?.[2]
    || ({ dashboard: t("overview"), settings: t("settings"), subscription: t("subscription"), portal: "Portail", "agency-tasks": "Relances", loans: t("loans"), leases: t("leases"), comparators: t("comparators"), "business-costs": t("businessCosts"), scenarios: t("scenario") } as Record<string, string>)[section]
    || t("overview");
  const requestCategoryLabels: Record<ServiceRequestCategory, string> = {
    maintenance: t("requestCategoryMaintenance"),
    plumbing: t("requestCategoryPlumbing"),
    electrical: t("requestCategoryElectrical"),
    heating: t("requestCategoryHeating"),
    water_damage: t("requestCategoryWaterDamage"),
    access: t("requestCategoryAccess"),
    other: t("requestCategoryOther"),
  };
  const userInitials = (authUser?.user_metadata?.full_name || authUser?.email || "IP").split(/[\s@]+/).filter(Boolean).slice(0, 2).map((part: string) => part[0].toUpperCase()).join("");

  if (authLoading) {
    return <AuthLoadingScreen message={t("sessionLoading")} />;
  }

  if (!isAuthenticated || sessionFailed) {
    return <AuthScreen language={language} mode={authMode} setMode={setAuthMode} error={error}
      onPasswordAuth={(email, password, signupBrand) => void authenticateWithPassword(email, password, authMode, signupBrand)}
      onOAuth={provider => void startOAuth(provider)} />;
  }

  if (!token || !organizationResolved) {
    return <AuthLoadingScreen message={error || (token ? t("organizationLoadError") : t("sessionLoading"))} />;
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-mark">IP</div>
        <div className="side-title">IMMO-PILOT</div>
        <div className="side-caption">REAL ESTATE INTELLIGENCE</div>
        <nav>
          <div className="nav-group"><span className="nav-group-label">Pilotage</span>{coreNav.map(renderNavItem)}</div>
          <div className="nav-group"><span className="nav-group-label">Opérations</span>{operationsNav.map(renderNavItem)}</div>
          {brand === "HOME" && <button className={`nav-item ${section === "loans" ? "active" : ""}`} aria-label={t("loans")} title={t("loans")} aria-current={section === "loans" ? "page" : undefined} onClick={() => setSection("loans")}>⌁ &nbsp; {t("loans")}</button>}
          {brand === "HOME" && <button className={`nav-item ${section === "leases" ? "active" : ""}`} aria-label={t("leases")} title={t("leases")} aria-current={section === "leases" ? "page" : undefined} onClick={() => setSection("leases")}>⌂ &nbsp; {t("leases")}</button>}
          {portalOverview && <button className={`nav-item ${section === "portal" ? "active" : ""}`} aria-label="Portail" title="Portail" aria-current={section === "portal" ? "page" : undefined} onClick={() => setSection("portal")}>▣ &nbsp; Portail</button>}
          {brand === "HOME" && <button className={`nav-item ${section === "comparators" ? "active" : ""}`} aria-label={t("comparators")} title={t("comparators")} onClick={() => setSection("comparators")}>⇄ &nbsp; {t("comparators")}</button>}
          {brand === "BUSINESS" && <button className={`nav-item ${section === "business-costs" ? "active" : ""}`} aria-label={t("businessCosts")} title={t("businessCosts")} onClick={() => setSection("business-costs")}>◉ &nbsp; {t("businessCosts")}</button>}
          {brand === "AGENCY" && <button className={`nav-item ${section === "agency-tasks" ? "active" : ""}`} aria-label="Relances" title="Relances" onClick={() => setSection("agency-tasks")}>✓ &nbsp; Relances</button>}
          {brand !== "PUBLIC" && <button className={`nav-item ${section === "scenarios" ? "active" : ""}`} aria-label={t("scenario")} title={t("scenario")} onClick={() => setSection("scenarios")}>⇄ &nbsp; {t("scenario")}</button>}
          <button className={`nav-item ${section === "subscription" ? "active" : ""}`} aria-label={t("subscription")} title={t("subscription")} onClick={() => setSection("subscription")}>◈ &nbsp; {t("subscription")}</button>
          <button className={`nav-item ${section === "settings" ? "active" : ""}`} aria-label={t("settings")} title={t("settings")} onClick={() => setSection("settings")}>⚙ &nbsp; {t("settings")}</button>
        </nav>
        <div className="sidebar-bottom">Socle commun · MVP 0.1</div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div><span className="eyebrow">{t("workspace")}</span><strong>{activeSectionLabel}</strong></div>
          <div className="top-right"><span className={`status-dot ${readiness && !readiness.overall_ready ? "warning" : ""}`}></span><span className="status-label">{readiness?.overall_ready === false ? "Action requise" : "Opérationnel"}</span><span className="user-chip"><span className="user-avatar">{userInitials}</span><span>{userEmail}</span></span><select value={currency} onChange={event => { setCurrency(event.target.value); localStorage.setItem("immopilot_currency", event.target.value); }} aria-label="Devise"><option>EUR</option><option>USD</option><option>GBP</option><option>CHF</option></select> <select value={language} onChange={event => { const next = event.target.value as Language; setLanguage(next); localStorage.setItem("immopilot_language", next); }} aria-label="Langue"><option value="fr">FR</option><option value="en">EN</option><option value="nl">NL</option><option value="de">DE</option><option value="es">ES</option><option value="it">IT</option><option value="pt">PT</option></select> <button className="logout-button" onClick={logout}>{t("logout")}</button></div>
        </header>

        <section className="content" aria-busy={loading}>
          <div className="hero">
            <div>
              <span className="eyebrow light">{portfolioLabel}</span>
              <h1>{t(copy[brand].taglineKey)}</h1>
              <p>{t(copy[brand].descriptionKey)}</p>
              <div className="hero-summary" aria-label="État du portefeuille">
                <span><strong>{properties.length}</strong> {propertyCountLabel}</span>
                <span><i className={`status-dot ${readiness && !readiness.overall_ready ? "warning" : ""}`}></i>{readiness?.overall_ready === false ? "Action requise" : "Opérationnel"}</span>
              </div>
            </div>
            <div className="brand-switch" aria-label={t("selectProduct")}>
              {(["PUBLIC", "BUSINESS", "HOME", "AGENCY"] as Brand[]).map(b =>
                <button
                  key={b}
                  className={brand === b ? "selected" : ""}
                  disabled={!organizations.some(organization => organization.brand === b)}
                  title={organizations.some(organization => organization.brand === b) ? undefined : "Aucune organisation pour cette marque"}
                  onClick={() => {
                    const target = organizations.find(organization => organization.brand === b);
                    if (target) {
                      setOrganizationId(String(target.id));
                      setBrand(target.brand);
                    }
                  }}
                >{b}</button>
              )}
            </div>
            <img className="hero-image" src={stripePlanImages[brand]} alt="" aria-hidden="true" />
          </div>

          <div className="section-heading">
            <div><span className="eyebrow">{t("portfolioView")}</span><h2>{copy[brand].name}</h2></div>
            <span className="period">{t("savedData")} · {t("allPeriods")} · {properties.length} {propertyCountLabel}</span>
          </div>

          <div className="portfolio-toolbar">
            <div className="portfolio-context"><span className="context-icon">⌂</span><span><strong>{t("portfolio")}</strong><br />{t("portfolioHelp")}</span></div>
            <div className="quick-actions">
              <button className="secondary-button" onClick={() => setSection("new-property")}>+ {t("addProperty")}</button>
              <button className="secondary-button" onClick={() => setSection("documents")}>{t("importData")}</button>
              <button className="secondary-button" onClick={() => setSection("map")}>{t("viewMap")}</button>
              <button className="secondary-button" onClick={() => setSection("subscription")}>Voir les offres</button>
            </div>
          </div>

          {error && <div className="notice error" role="alert"><span>{error}</span><button className="notice-close" aria-label="Fermer" onClick={() => setError("")}>×</button></div>}
          {message && <div className="notice" role="status"><span>{message}</span><button className="notice-close" aria-label="Fermer" onClick={() => setMessage("")}>×</button></div>}
          {section === "dashboard" && <div className="metrics dashboard-kpis">
            <Metric label={t("properties")} value={summary?.property_count ?? "—"} note={t("recordedProperties")} icon="⌂" />
            <Metric label={t("totalSurface")} value={summary ? `${summary.total_surface_m2.toLocaleString("fr-FR")} m²` : "—"} note={t("declaredSurface")} icon="▦" />
            <Metric label={t("recordedExpenses")} value={summary ? money.format(summary.total_expenses) : "—"} note={t("enteredExpenses")} icon="€" />
            <Metric label={t("averageCost")} value={summary ? `${money.format(summary.average_cost_per_m2)}/m²` : "—"} note={t("simplifiedMvp")} icon="↗" />
            <Metric label={t("occupancy")} value={summary ? `${summary.occupancy_rate.toLocaleString("fr-FR")}%` : "—"} note={`${summary?.occupied_property_count ?? 0} ${t("occupiedAssets")}`} icon="●" />
            <Metric label={t("costPerOccupant")} value={summary ? money.format(summary.average_cost_per_occupant) : "—"} note={`${summary?.total_occupants ?? 0} ${t("occupants")}`} icon="◎" />
            {brand === "HOME" && <Metric label={t("monthlyBudget")} value={homeBudget ? money.format(homeBudget.monthly_expenses) : "—"} note={`${t("charges")} : ${homeBudget ? money.format(homeBudget.monthly_interest_cost) : "—"} · ${t("capital")} : ${homeBudget ? money.format(homeBudget.monthly_principal_repayment) : "—"}`} icon="€" />}
            {brand === "HOME" && <Metric label={t("outstandingDebt")} value={homeBudget ? money.format(homeBudget.outstanding_principal) : "—"} note={t("recordedLoans")} icon="⌁" />}
            <Metric label={t("upcomingDeadlines")} value={summary?.upcoming_contract_count ?? "—"} note={t("contracts90")} icon="!" />
          </div>}
          {section === "dashboard" && <section className="panel standalone-panel">
            <div className="panel-head"><div><span className="eyebrow">{t("benchmark")}</span><h3>{t("propertyCost")}</h3></div><span className="count">{benchmark?.sample_size ?? 0} organisation(s)</span></div>
            {benchmark?.available ? <div className="analysis-grid">
              <Metric label={t("yourCost")} value={benchmark.organization_cost_per_m2 == null ? "—" : `${money.format(benchmark.organization_cost_per_m2)}/m²`} note={t("organizationData")} icon="◎" />
              <Metric label={t("comparableMedian")} value={benchmark.median_cost_per_m2 == null ? "—" : `${money.format(benchmark.median_cost_per_m2)}/m²`} note={t("anonymizedSample")} icon="↔" />
            </div> : <div className="empty"><strong>{t("noBenchmark")}</strong><span>{benchmark?.reason || t("benchmarkReason")}</span></div>}
            <p className="analysis-note">{t("noOrganizationIds")} {t("eurOnly")}</p>
          </section>}

          {section === "dashboard" && <div className="portfolio-grid">
            <section className="portfolio-card">
              <div className="panel-head"><div><span className="eyebrow">{t("propertyComposition")}</span><h3>{t("assetTypes")}</h3></div><span className="count">{propertyTypes.length} {t("typeCount")}</span></div>
              <div className="portfolio-bars">{propertyTypes.length === 0 ? <div className="empty"><strong>{t("noAsset")}</strong><span>{t("addAssetHint")}</span></div> : propertyTypes.map(type => {
                const count = properties.filter(property => property.property_type === type).length;
                const ratio = properties.length ? Math.round((count / properties.length) * 100) : 0;
                return <div className="portfolio-bar-row" key={type}><span>{type}</span><div className="portfolio-bar"><i style={{ width: `${ratio}%` }} /></div><strong>{count}</strong></div>;
              })}</div>
            </section>
            <section className="portfolio-card">
              <div className="panel-head"><div><span className="eyebrow">{t("occupancyState")}</span><h3>{t("availability")}</h3></div><span className="count">{summary?.occupancy_rate ?? 0}%</span></div>
              <div className="portfolio-kpis"><div className="portfolio-kpi"><strong>{occupiedCount}</strong><span>{t("occupied")}</span></div><div className="portfolio-kpi"><strong>{vacantCount}</strong><span>{t("vacant")}</span></div><div className="portfolio-kpi"><strong>{maintenance.filter(item => item.status !== "completed").length}</strong><span>{t("openMaintenance")}</span></div><div className="portfolio-kpi"><strong>{summary?.upcoming_contract_count ?? 0}</strong><span>{t("upcoming")}</span></div></div>
            </section>
          </div>}

          {section === "properties" && <section className="panel standalone-panel">
            <div className="panel-head"><div><span className="eyebrow">{t("propertySection")}</span><h3>{t("propertySection")}</h3></div><span className="count">{filteredProperties.length}/{properties.length} {propertyCountLabel}</span><button className="primary-button" onClick={() => setSection("new-property")}>{t("addProperty")}</button></div>
            <div className="property-filters"><input placeholder="Rechercher un bien, une ville…" value={propertySearch} onChange={event => setPropertySearch(event.target.value)} /><select value={propertyTypeFilter} onChange={event => setPropertyTypeFilter(event.target.value)}><option value="all">Tous les types</option>{propertyTypes.map(type => <option key={type} value={type}>{type}</option>)}</select><select value={propertyStatusFilter} onChange={event => setPropertyStatusFilter(event.target.value)}><option value="all">Tous les statuts</option><option value="occupied">Occupé</option><option value="vacant">Vacant</option><option value="archived">Archivé</option></select></div>
            <div className="asset-grid">{filteredProperties.map(p => <article className="asset-card" key={p.id}><img className="asset-photo" src={assetUrl(p.property_type.toLowerCase().includes("logement") ? "offer-home.jpg" : brand === "PUBLIC" ? "offer-public.jpg" : "offer-business.jpg")} alt="" loading="lazy" /><div className="asset-card-top"><div className="property-icon">⌂</div><span className={`status-badge ${p.status.toLowerCase() === "vacant" ? "vacant" : p.status.toLowerCase() === "archived" ? "archived" : ""}`}>{p.status}</span></div><h4>{p.name}</h4><p>{p.property_type} · {[p.address, p.city].filter(Boolean).join(", ") || "Adresse non renseignée"}</p><div className="asset-card-meta"><span><strong>{p.surface_m2.toLocaleString("fr-FR")}</strong> m²</span><span>{p.estimated_value ? money.format(p.estimated_value) : "Valeur non renseignée"}</span></div><div className="asset-card-actions"><button className="secondary-button" type="button" onClick={() => openPropertyEditor(p)}>Modifier</button><button className="secondary-button" type="button" onClick={() => { setMapPropertyId(p.id); setSection("map"); }}>Carte</button><button className="secondary-button" type="button" onClick={() => setSection("expenses")}>Dépenses</button></div></article>)}</div>
          </section>}

          {section === "map" && <section className="panel standalone-panel">
            <div className="panel-head"><div><span className="eyebrow">{t("map")}</span><h3>{t("map")}</h3></div><span className="count">{properties.length} {propertyCountLabel}</span></div>
            <p className="analysis-note">Les adresses restent dans votre navigateur. L’ouverture d’une carte externe n’est effectuée qu’après votre action. Cartographie : <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap</a>.</p>
            <div className="property-list">{properties.map(property => <div className={`property-row ${mapPropertyId === property.id ? "selected-row" : ""}`} key={property.id}><div className="property-icon">⌖</div><div className="property-info"><strong>{property.name}</strong><span>{[property.address, property.city, property.country].filter(Boolean).join(", ") || "Adresse non renseignée"}</span></div><button className="secondary-button" type="button" onClick={() => openPropertyEditor(property)}>Modifier</button><button className="secondary-button" type="button" disabled={!property.address && !property.city} onClick={() => window.open(`https://www.openstreetmap.org/search?query=${encodeURIComponent([property.address, property.city, property.country].filter(Boolean).join(", "))}`, "_blank", "noopener,noreferrer")}>Ouvrir la carte</button></div>)}</div>
          </section>}

          {section === "new-property" && <section className="panel standalone-panel"><div className="panel-head"><div><span className="eyebrow">{t("propertySection")}</span><h3>{t("newProperty")}</h3></div></div><form className="data-form" onSubmit={addProperty}><input required placeholder="Nom du bien" value={newProperty.name} onChange={e => setNewProperty({ ...newProperty, name: e.target.value })} /><input placeholder="Ville" value={newProperty.city} onChange={e => setNewProperty({ ...newProperty, city: e.target.value })} /><input required type="number" min="0" placeholder="Surface m²" value={newProperty.surface_m2} onChange={e => setNewProperty({ ...newProperty, surface_m2: e.target.value })} /><select value={newProperty.property_type} onChange={e => setNewProperty({ ...newProperty, property_type: e.target.value })}><option>Bureau</option><option>Commerce</option><option>Logement</option><option>Entrepôt</option></select><button className="primary-button" type="submit">{t("save")}</button></form></section>}

          {section === "expenses" && (() => {
            const visibleExpenses = expenses.filter(expense =>
              (expensePropertyFilter === "all" || String(expense.property_id) === expensePropertyFilter) &&
              (expenseCategoryFilter === "all" || expense.category === expenseCategoryFilter) &&
              (expenseStatusFilter === "all" || expense.status === expenseStatusFilter) &&
              (!expenseDateFilter || expense.expense_date >= expenseDateFilter)
            );
            const visibleTotal = visibleExpenses.reduce((total, expense) => total + expense.amount, 0);
            return <section className="panel standalone-panel">
              <div className="panel-head"><div><span className="eyebrow">{t("expenses")}</span><h3>{t("expensesSection")}</h3></div><span className="count">{visibleExpenses.length} · {money.format(visibleTotal)}</span></div>
              <form className="data-form expense-form" onSubmit={addExpense}>
                <label>Bien<select required value={newExpense.property_id} onChange={e => setNewExpense({ ...newExpense, property_id: e.target.value })}><option value="">{t("chooseProperty")}</option>{properties.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
                <label>Catégorie<select value={newExpense.category} onChange={e => setNewExpense({ ...newExpense, category: e.target.value })}><option>Énergie</option><option>Loyer</option><option>Maintenance</option><option>Assurance</option><option>Travaux</option><option>Autres</option></select></label>
                <label>Montant TTC<input required type="number" min="0.01" step="0.01" placeholder="0,00" value={newExpense.amount} onChange={e => setNewExpense({ ...newExpense, amount: e.target.value })} /></label>
                <label>Montant HT<input type="number" min="0.01" step="0.01" placeholder="Optionnel" value={newExpense.amount_excl_tax} onChange={e => setNewExpense({ ...newExpense, amount_excl_tax: e.target.value })} /></label>
                <label>Date de dépense<input required type="date" value={newExpense.expense_date} onChange={e => setNewExpense({ ...newExpense, expense_date: e.target.value })} /></label>
                <label>Date de paiement<input type="date" value={newExpense.payment_date} onChange={e => setNewExpense({ ...newExpense, payment_date: e.target.value })} /></label>
                <label>Statut<select value={newExpense.status} onChange={e => setNewExpense({ ...newExpense, status: e.target.value as Expense["status"] })}><option value="planned">Planifiée</option><option value="estimated">Estimée</option><option value="paid">Payée</option><option value="overdue">En retard</option><option value="cancelled">Annulée</option></select></label>
                <button className="primary-button" type="submit">{t("save")}</button>
              </form>
              <div className="expense-filters">
                <select aria-label="Filtrer par bien" value={expensePropertyFilter} onChange={e => setExpensePropertyFilter(e.target.value)}><option value="all">Tous les biens</option>{properties.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
                <select aria-label="Filtrer par catégorie" value={expenseCategoryFilter} onChange={e => setExpenseCategoryFilter(e.target.value)}><option value="all">Toutes les catégories</option>{Array.from(new Set(expenses.map(expense => expense.category))).map(category => <option key={category}>{category}</option>)}</select>
                <select aria-label="Filtrer par statut" value={expenseStatusFilter} onChange={e => setExpenseStatusFilter(e.target.value)}><option value="all">Tous les statuts</option><option value="planned">Planifiée</option><option value="estimated">Estimée</option><option value="paid">Payée</option><option value="overdue">En retard</option><option value="cancelled">Annulée</option></select>
                <input aria-label="Dépenses à partir du" type="date" value={expenseDateFilter} onChange={e => setExpenseDateFilter(e.target.value)} />
              </div>
              <div className="property-list expense-list">{visibleExpenses.map(expense => {
                const property = properties.find(item => item.id === expense.property_id);
                return <div className="property-row" key={expense.id}>
                  <div className="property-icon">€</div><div className="property-info"><strong>{expense.category} · {property?.name || "Bien inconnu"}</strong><span>{expense.expense_date} · {expense.status}</span></div><div className="property-area">{money.format(expense.amount)} <button className="secondary-button" type="button" onClick={() => setEditingExpense({ ...expense })}>Modifier</button><button className="secondary-button danger-button" type="button" onClick={() => deleteExpense(expense)}>Supprimer</button></div>
                </div>;
              })}</div>
              {editingExpense && <form className="data-form expense-edit-form" onSubmit={updateExpense}>
                <label>Catégorie<input required value={editingExpense.category} onChange={e => setEditingExpense({ ...editingExpense, category: e.target.value })} /></label>
                <label>Montant TTC<input required type="number" min="0.01" step="0.01" value={editingExpense.amount} onChange={e => setEditingExpense({ ...editingExpense, amount: Number(e.target.value) })} /></label>
                <label>Montant HT<input type="number" min="0.01" step="0.01" value={editingExpense.amount_excl_tax ?? ""} onChange={e => setEditingExpense({ ...editingExpense, amount_excl_tax: e.target.value ? Number(e.target.value) : null })} /></label>
                <label>Date de dépense<input required type="date" value={editingExpense.expense_date} onChange={e => setEditingExpense({ ...editingExpense, expense_date: e.target.value })} /></label>
                <label>Date de paiement<input type="date" value={editingExpense.payment_date || ""} onChange={e => setEditingExpense({ ...editingExpense, payment_date: e.target.value || null })} /></label>
                <label>Statut<select value={editingExpense.status} onChange={e => setEditingExpense({ ...editingExpense, status: e.target.value as Expense["status"] })}><option value="planned">Planifiée</option><option value="estimated">Estimée</option><option value="paid">Payée</option><option value="overdue">En retard</option><option value="cancelled">Annulée</option></select></label>
                <button className="primary-button" type="submit">{t("save")}</button><button className="secondary-button" type="button" onClick={() => setEditingExpense(null)}>Annuler</button>
              </form>}
            </section>;
          })()}

          {section === "business-costs" && (() => {
            const query = businessCostSearch.trim().toLowerCase();
            const visibleCosts = businessCosts.filter(cost =>
              (!query || `${cost.activity} ${cost.notes}`.toLowerCase().includes(query)) &&
              (businessCostActivityFilter === "all" || cost.activity === businessCostActivityFilter) &&
              (!businessCostStartFilter || cost.period_end >= businessCostStartFilter) &&
              (!businessCostEndFilter || cost.period_start <= businessCostEndFilter)
            );
            const visibleTotal = visibleCosts.reduce((total, cost) => total + cost.amount, 0);
            return <section className="panel standalone-panel">
              <div className="panel-head"><div><span className="eyebrow">BUSINESS</span><h3>{t("businessCostSection")}</h3></div><span className="count">{visibleCosts.length} · {money.format(visibleTotal)}</span></div>
              {businessCostSummary && <div className="analysis-grid"><Metric label="Total converti" value={money.format(businessCostSummary.total_amount)} note={businessCostSummary.currency} icon="€" /><Metric label="Effectif cumulé" value={businessCostSummary.total_employees} note="sur les lignes saisies" icon="♙" /><Metric label="Coût par salarié" value={money.format(businessCostSummary.cost_per_employee)} note="moyenne pondérée" icon="◉" /></div>}
              <form className="data-form inline-form" onSubmit={addBusinessCost}><input required placeholder="Activité" value={newBusinessCost.activity} onChange={e => setNewBusinessCost({ ...newBusinessCost, activity: e.target.value })} /><input required type="number" min="0" placeholder="Effectif" value={newBusinessCost.employee_count} onChange={e => setNewBusinessCost({ ...newBusinessCost, employee_count: e.target.value })} /><input required type="number" min="0.01" step="0.01" placeholder="Montant" value={newBusinessCost.amount} onChange={e => setNewBusinessCost({ ...newBusinessCost, amount: e.target.value })} /><input required type="date" value={newBusinessCost.period_start} onChange={e => setNewBusinessCost({ ...newBusinessCost, period_start: e.target.value })} /><input required type="date" value={newBusinessCost.period_end} onChange={e => setNewBusinessCost({ ...newBusinessCost, period_end: e.target.value })} /><button className="primary-button">Ajouter</button></form>
              <div className="property-filters"><input placeholder="Rechercher une activité…" value={businessCostSearch} onChange={e => setBusinessCostSearch(e.target.value)} /><select aria-label="Filtrer par activité" value={businessCostActivityFilter} onChange={e => setBusinessCostActivityFilter(e.target.value)}><option value="all">Toutes les activités</option>{Array.from(new Set(businessCosts.map(cost => cost.activity))).map(activity => <option key={activity} value={activity}>{activity}</option>)}</select><input aria-label="Coûts à partir du" type="date" value={businessCostStartFilter} onChange={e => setBusinessCostStartFilter(e.target.value)} /><input aria-label="Coûts jusqu'au" type="date" value={businessCostEndFilter} onChange={e => setBusinessCostEndFilter(e.target.value)} /></div>
              <div className="property-list">{visibleCosts.map(cost => <div className="property-row" key={cost.id}><div className="property-icon">◉</div><div className="property-info"><strong>{cost.activity}</strong><span>{cost.period_start} → {cost.period_end} · {cost.employee_count} salarié(s) · {cost.currency}</span></div><div className="property-area">{money.format(cost.amount)} <button className="secondary-button" type="button" onClick={() => setEditingBusinessCost({ ...cost })}>Modifier</button><button className="secondary-button danger-button" type="button" onClick={() => deleteBusinessCost(cost)}>Supprimer</button></div></div>)}</div>
              {editingBusinessCost && <form className="data-form inline-form" onSubmit={updateBusinessCost}><input required value={editingBusinessCost.activity} onChange={e => setEditingBusinessCost({ ...editingBusinessCost, activity: e.target.value })} /><input required type="number" min="0" value={editingBusinessCost.employee_count} onChange={e => setEditingBusinessCost({ ...editingBusinessCost, employee_count: Number(e.target.value) })} /><input required type="number" min="0.01" step="0.01" value={editingBusinessCost.amount} onChange={e => setEditingBusinessCost({ ...editingBusinessCost, amount: Number(e.target.value) })} /><input required type="date" value={editingBusinessCost.period_start} onChange={e => setEditingBusinessCost({ ...editingBusinessCost, period_start: e.target.value })} /><input required type="date" value={editingBusinessCost.period_end} onChange={e => setEditingBusinessCost({ ...editingBusinessCost, period_end: e.target.value })} /><button className="primary-button" type="submit">{t("save")}</button><button className="secondary-button" type="button" onClick={() => setEditingBusinessCost(null)}>Annuler</button></form>}
            </section>;
          })()}

          {section === "contracts" && (() => {
            const today = new Date().toISOString().slice(0, 10);
            const expiryLimit = contractExpiryFilter === "30" ? new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10) : contractExpiryFilter === "90" ? new Date(Date.now() + 90 * 86400000).toISOString().slice(0, 10) : null;
            const visibleContracts = contracts.filter(contract =>
              (contractStatusFilter === "all" || contract.status === contractStatusFilter) &&
              (!expiryLimit || Boolean(contract.end_date && contract.end_date >= today && contract.end_date <= expiryLimit))
            );
            const expiringSoon = contracts.filter(contract => contract.end_date && contract.end_date >= today && contract.end_date <= new Date(Date.now() + 90 * 86400000).toISOString().slice(0, 10)).length;
            return <section className="panel standalone-panel">
              <div className="panel-head"><div><span className="eyebrow">{t("contracts")}</span><h3>{t("activeContracts")}</h3></div><span className="count">{visibleContracts.length}/{contracts.length} · {expiringSoon} à échéance sous 90 jours</span></div>
              <form className="data-form contract-form" onSubmit={addContract}>
                <label>Bien<select required value={newContract.property_id} onChange={e => setNewContract({ ...newContract, property_id: e.target.value })}><option value="">{t("chooseProperty")}</option>{properties.map(property => <option key={property.id} value={property.id}>{property.name}</option>)}</select></label>
                <label>Type<input required value={newContract.contract_type} onChange={e => setNewContract({ ...newContract, contract_type: e.target.value })} /></label>
                <label>Fournisseur<input value={newContract.supplier} onChange={e => setNewContract({ ...newContract, supplier: e.target.value })} /></label>
                <label>Référence<input value={newContract.reference} onChange={e => setNewContract({ ...newContract, reference: e.target.value })} /></label>
                <label>Début<input required type="date" value={newContract.start_date} onChange={e => setNewContract({ ...newContract, start_date: e.target.value })} /></label>
                <label>Fin<input type="date" value={newContract.end_date} onChange={e => setNewContract({ ...newContract, end_date: e.target.value })} /></label>
                <label>Montant<input type="number" min="0" step="0.01" value={newContract.amount} onChange={e => setNewContract({ ...newContract, amount: e.target.value })} /></label>
                <label>Fréquence<select value={newContract.payment_frequency} onChange={e => setNewContract({ ...newContract, payment_frequency: e.target.value })}><option value="monthly">Mensuelle</option><option value="quarterly">Trimestrielle</option><option value="annual">Annuelle</option><option value="one_off">Ponctuelle</option></select></label>
                <button className="primary-button" type="submit">Ajouter le contrat</button>
              </form>
              <div className="expense-filters">
                <select aria-label="Filtrer par statut" value={contractStatusFilter} onChange={e => setContractStatusFilter(e.target.value)}><option value="all">Tous les statuts</option><option value="active">Actifs</option><option value="draft">Brouillons</option><option value="suspended">Suspendus</option><option value="terminated">Résiliés</option><option value="expired">Expirés</option></select>
                <select aria-label="Filtrer par échéance" value={contractExpiryFilter} onChange={e => setContractExpiryFilter(e.target.value)}><option value="all">Toutes les échéances</option><option value="30">Sous 30 jours</option><option value="90">Sous 90 jours</option></select>
              </div>
              <div className="property-list">{visibleContracts.map(contract => {
                const property = properties.find(item => item.id === contract.property_id);
                const isExpiring = Boolean(contract.end_date && contract.end_date >= today && contract.end_date <= new Date(Date.now() + 90 * 86400000).toISOString().slice(0, 10));
                return <div className="property-row" key={contract.id}>
                  <div className="property-icon">▧</div><div className="property-info"><strong>{contract.contract_type} · {contract.supplier || "Fournisseur non renseigné"}</strong><span>{property?.name || "Bien inconnu"} · {contract.reference || "Sans référence"} · fin {formatDate(contract.end_date)}</span></div><span className={`status-badge ${isExpiring ? "vacant" : ""}`}>{contract.status}{isExpiring ? " · bientôt à échéance" : ""}</span><div className="property-area">{money.format(contract.amount)} <button className="secondary-button" type="button" onClick={() => setEditingContract({ ...contract })}>Modifier</button><button className="secondary-button danger-button" type="button" onClick={() => deleteContract(contract)}>Supprimer</button></div>
                </div>;
              })}</div>
              {editingContract && <form className="data-form contract-edit-form" onSubmit={updateContract}>
                <label>Type<input required value={editingContract.contract_type} onChange={e => setEditingContract({ ...editingContract, contract_type: e.target.value })} /></label>
                <label>Fournisseur<input value={editingContract.supplier} onChange={e => setEditingContract({ ...editingContract, supplier: e.target.value })} /></label>
                <label>Fin<input type="date" value={editingContract.end_date || ""} onChange={e => setEditingContract({ ...editingContract, end_date: e.target.value || null })} /></label>
                <label>Statut<select value={editingContract.status} onChange={e => setEditingContract({ ...editingContract, status: e.target.value as Contract["status"] })}><option value="draft">Brouillon</option><option value="active">Actif</option><option value="suspended">Suspendu</option><option value="terminated">Résilié</option><option value="expired">Expiré</option></select></label>
                <label>Montant<input type="number" min="0" step="0.01" value={editingContract.amount} onChange={e => setEditingContract({ ...editingContract, amount: Number(e.target.value) })} /></label>
                <button className="primary-button" type="submit">{t("save")}</button><button className="secondary-button" type="button" onClick={() => setEditingContract(null)}>Annuler</button>
              </form>}
            </section>;
          })()}

          {section === "sites" && (() => {
            const query = siteSearch.trim().toLowerCase();
            const visibleSites = sites.filter(site => (!query || `${site.name} ${site.code}`.toLowerCase().includes(query)) && (siteTypeFilter === "all" || site.site_type === siteTypeFilter));
            const sitePropertyCount = (siteId: number) => properties.filter(property => property.site_id === siteId).length;
            return <section className="panel standalone-panel">
              <div className="panel-head"><div><span className="eyebrow">{t("organization")}</span><h3>{t("sites")}</h3></div><span className="count">{visibleSites.length}/{sites.length} site(s)</span></div>
              <form className="data-form inline-form" onSubmit={addSite}><input required placeholder="Nom du site" value={newSite.name} onChange={e => setNewSite({ ...newSite, name: e.target.value })} /><input required pattern="[A-Za-z0-9][A-Za-z0-9_-]*" placeholder="Code unique" value={newSite.code} onChange={e => setNewSite({ ...newSite, code: e.target.value.toUpperCase() })} /><select value={newSite.site_type} onChange={e => setNewSite({ ...newSite, site_type: e.target.value })}><option value="site">Site</option><option value="headquarters">Siège</option><option value="branch">Agence</option><option value="warehouse">Entrepôt</option></select><button className="primary-button">Ajouter</button></form>
              <div className="property-filters"><input placeholder="Rechercher un site ou un code…" value={siteSearch} onChange={e => setSiteSearch(e.target.value)} /><select value={siteTypeFilter} onChange={e => setSiteTypeFilter(e.target.value)}><option value="all">Tous les types</option>{Array.from(new Set(sites.map(site => site.site_type))).map(type => <option key={type} value={type}>{type}</option>)}</select></div>
              <div className="property-list">{visibleSites.map(site => <div className="property-row" key={site.id}><div className="property-icon">▦</div><div className="property-info"><strong>{site.name}</strong><span>{site.code} · {site.site_type} · {sitePropertyCount(site.id)} bien(s){site.parent_id ? " · site rattaché" : ""}</span></div><button className="secondary-button" onClick={() => setEditingSite({ ...site })}>Modifier</button><button className="secondary-button" onClick={() => deactivateSite(site.id)}>Désactiver</button></div>)}</div>
              {editingSite && <form className="data-form inline-form" onSubmit={updateSite}><input required value={editingSite.name} onChange={e => setEditingSite({ ...editingSite, name: e.target.value })} /><input required pattern="[A-Za-z0-9][A-Za-z0-9_-]*" value={editingSite.code} onChange={e => setEditingSite({ ...editingSite, code: e.target.value.toUpperCase() })} /><select value={editingSite.site_type} onChange={e => setEditingSite({ ...editingSite, site_type: e.target.value })}><option value="site">Site</option><option value="headquarters">Siège</option><option value="branch">Agence</option><option value="warehouse">Entrepôt</option></select><button className="primary-button" type="submit">{t("save")}</button><button className="secondary-button" type="button" onClick={() => setEditingSite(null)}>Annuler</button></form>}
            </section>;
          })()}

          {section === "members" && <section className="panel standalone-panel"><div className="panel-head"><div><span className="eyebrow">{t("organization")}</span><h3>{t("members")}</h3></div><span className="count">{members.filter(member => member.is_active).length} actif(s)</span></div><form className="data-form inline-form" onSubmit={inviteMember}><input required type="email" placeholder="Email du membre existant" value={newMember.email} onChange={e => setNewMember({ ...newMember, email: e.target.value })} /><select value={newMember.role} onChange={e => setNewMember({ ...newMember, role: e.target.value })}><option>collaborateur</option><option>gestionnaire</option><option>analyste</option><option>lecteur</option></select><button className="primary-button">Ajouter</button></form><div className="property-list">{members.map(member => <div className="property-row" key={member.id}><div className="property-icon">♙</div><div className="property-info"><strong>Membre #{member.user_id}</strong><span>{member.role} · {member.is_active ? "Actif" : "Désactivé"}</span></div>{member.is_active && <button className="secondary-button" onClick={() => deactivateMember(member.id)}>Désactiver</button>}</div>)}</div></section>}

          {section === "documents" && (() => {
            const today = new Date().toISOString().slice(0, 10);
            const query = documentSearch.trim().toLowerCase();
            const visibleDocuments = documents.filter(document =>
              (!query || document.filename.toLowerCase().includes(query)) &&
              (documentTypeFilter === "all" || document.content_type === documentTypeFilter) &&
              (documentPropertyFilter === "all" || String(document.property_id || "") === documentPropertyFilter)
            );
            const expiringDocuments = documents.filter(document => document.retention_until && document.retention_until >= today && document.retention_until <= new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10)).length;
            return <section className="panel standalone-panel">
              <div className="panel-head"><div><span className="eyebrow">{t("conformity")}</span><h3>{t("documents")}</h3></div><span className="count">{visibleDocuments.length}/{documents.length} · {expiringDocuments} rétention(s) proche(s)</span></div>
              <form className="data-form inline-form" onSubmit={uploadDocument}><input required name="document" type="file" accept=".pdf,.png,.jpg,.jpeg,.txt" /><select value={documentUploadProperty} onChange={event => setDocumentUploadProperty(event.target.value)} aria-label="Associer à un bien"><option value="">Sans bien associé</option>{properties.map(property => <option key={property.id} value={property.id}>{property.name}</option>)}</select><input required type="number" min="1" max="3650" value={retentionDays} onChange={event => setRetentionDays(event.target.value)} aria-label="Durée de rétention en jours" /><button className="primary-button">Téléverser</button></form>
              <form className="data-form inline-form" onSubmit={importData}><select name="resource" aria-label="Ressource à importer"><option value="properties">Biens immobiliers</option><option value="expenses">Dépenses</option></select><input required name="data-file" type="file" accept=".pdf,.csv,.xlsx" /><label className="settings-field"><span>Mode prévisualisation</span><input type="checkbox" checked={importPreview} onChange={event => setImportPreview(event.target.checked)} /></label><button className="secondary-button">{importPreview ? "Prévisualiser" : "Importer" } PDF/CSV/XLSX</button></form>
              <div className="inline-actions"><span className="panel-subtitle">Besoin d’un format de départ ?</span><button type="button" className="secondary-button" onClick={() => downloadImportTemplate("properties")}>Modèle biens CSV</button><button type="button" className="secondary-button" onClick={() => downloadImportTemplate("expenses")}>Modèle dépenses CSV</button></div>
              {importResult && <div className="import-summary"><strong>{importResult.preview ? "Prévisualisation de l’import" : "Résultat de l’import"}</strong><span>{importResult.detected_rows} détectée(s) · {importResult.imported_rows} valide(s) · {importResult.rejected_rows} rejetée(s) · {importResult.duplicate_potentials} doublon(s) potentiel(s)</span>{importResult.preview && <span>Aucune donnée n’a été enregistrée.</span>}{importResult.ocr_required && <span>OCR requis pour ce PDF : aucun texte extractible n’a été détecté.</span>}{importResult.rejections.length > 0 && <ul>{importResult.rejections.map(item => <li key={`${item.line}-${item.reason}`}>Ligne {item.line} : {item.reason}</li>)}</ul>}</div>}
              <div className="property-filters"><input placeholder="Rechercher un fichier…" value={documentSearch} onChange={event => setDocumentSearch(event.target.value)} /><select aria-label="Filtrer par type" value={documentTypeFilter} onChange={event => setDocumentTypeFilter(event.target.value)}><option value="all">Tous les types</option>{Array.from(new Set(documents.map(document => document.content_type))).map(type => <option key={type} value={type}>{type}</option>)}</select><select aria-label="Filtrer par bien" value={documentPropertyFilter} onChange={event => setDocumentPropertyFilter(event.target.value)}><option value="all">Tous les biens</option>{properties.map(property => <option key={property.id} value={property.id}>{property.name}</option>)}</select></div>
              <button className="secondary-button" onClick={purgeExpiredDocuments}>Purger les documents expirés</button>
              <button className="secondary-button" onClick={retryDocumentStorageCleanup}>Relancer le stockage</button>
              <div className="property-list">{visibleDocuments.map(document => {
                const property = properties.find(item => item.id === document.property_id);
                const expiring = Boolean(document.retention_until && document.retention_until >= today && document.retention_until <= new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10));
                return <div className="property-row" key={document.id}><div className="property-icon">▤</div><div className="property-info"><strong>{document.filename}</strong><span>{document.content_type} · {(document.size_bytes / 1024).toFixed(0)} Ko · {property?.name || "Sans bien associé"} · rétention {document.retention_until || "non définie"}</span></div>{expiring && <span className="status-badge vacant">Bientôt expiré</span>}<button className="secondary-button" onClick={() => downloadDocument(document)}>Ouvrir</button><button className="secondary-button danger-button" onClick={() => deleteDocument(document.id)}>Supprimer</button></div>;
              })}</div>
            </section>;
          })()}

          {section === "interactions" && <section className="panel standalone-panel"><div className="panel-head"><div><span className="eyebrow">RELATION PARTIES PRENANTES</span><h3>Interactions administratives</h3></div><span className="count">{stakeholderInteractions.filter(item => item.status !== "resolved" && item.status !== "archived").length} à suivre</span></div><p className="analysis-note">Centralisez les échanges avec le propriétaire, le locataire, l’assureur et les prestataires, avec une prochaine action explicite.</p><form className="data-form" onSubmit={addStakeholderInteraction}><select required value={newStakeholderInteraction.property_id} onChange={e => setNewStakeholderInteraction({ ...newStakeholderInteraction, property_id: e.target.value })}><option value="">Bien concerné</option>{properties.map(property => <option key={property.id} value={property.id}>{property.name}</option>)}</select><select value={newStakeholderInteraction.stakeholder_type} onChange={e => setNewStakeholderInteraction({ ...newStakeholderInteraction, stakeholder_type: e.target.value as StakeholderInteraction["stakeholder_type"] })}><option value="owner">Propriétaire</option><option value="tenant">Locataire</option><option value="insurer">Assurance</option><option value="provider">Prestataire</option></select><input required placeholder="Nom du contact" value={newStakeholderInteraction.stakeholder_name} onChange={e => setNewStakeholderInteraction({ ...newStakeholderInteraction, stakeholder_name: e.target.value })} /><input type="email" placeholder="Email" value={newStakeholderInteraction.contact_email} onChange={e => setNewStakeholderInteraction({ ...newStakeholderInteraction, contact_email: e.target.value })} /><select value={newStakeholderInteraction.channel} onChange={e => setNewStakeholderInteraction({ ...newStakeholderInteraction, channel: e.target.value })}><option value="email">Email</option><option value="phone">Téléphone</option><option value="portal">Portail</option><option value="meeting">Réunion</option><option value="letter">Courrier</option></select><select value={newStakeholderInteraction.direction} onChange={e => setNewStakeholderInteraction({ ...newStakeholderInteraction, direction: e.target.value as StakeholderInteraction["direction"] })}><option value="outbound">Sortant</option><option value="inbound">Entrant</option></select><input required placeholder="Objet" value={newStakeholderInteraction.subject} onChange={e => setNewStakeholderInteraction({ ...newStakeholderInteraction, subject: e.target.value })} /><textarea placeholder="Résumé de l’échange et décision" value={newStakeholderInteraction.message} onChange={e => setNewStakeholderInteraction({ ...newStakeholderInteraction, message: e.target.value })} /><select value={newStakeholderInteraction.status} onChange={e => setNewStakeholderInteraction({ ...newStakeholderInteraction, status: e.target.value as StakeholderInteraction["status"] })}><option value="open">À traiter</option><option value="waiting">En attente</option><option value="resolved">Résolu</option></select><input type="date" aria-label="Prochaine action" value={newStakeholderInteraction.next_action_date} onChange={e => setNewStakeholderInteraction({ ...newStakeholderInteraction, next_action_date: e.target.value })} /><button className="primary-button">Enregistrer l’interaction</button></form><div className="property-list">{stakeholderInteractions.map(item => { const property = properties.find(current => current.id === item.property_id); return <div className="property-row" key={item.id}><div className="property-icon">↔</div><div className="property-info"><strong>{item.subject}</strong><span>{item.stakeholder_name} · {item.stakeholder_type} · {property?.name || "Bien inconnu"} · {item.channel}</span><span>{item.message || "Aucun résumé"} · prochaine action : {item.next_action_date || "non définie"}</span></div><select aria-label={`Statut de ${item.subject}`} value={item.status} onChange={e => void updateStakeholderInteraction(item, { status: e.target.value as StakeholderInteraction["status"] })}><option value="open">À traiter</option><option value="waiting">En attente</option><option value="resolved">Résolu</option><option value="archived">Archivé</option></select><input type="date" aria-label={`Prochaine action de ${item.subject}`} value={item.next_action_date || ""} onChange={e => void updateStakeholderInteraction(item, { next_action_date: e.target.value || null })} /></div>; })}</div></section>}
          {section === "maintenance" && <section className="panel standalone-panel"><div className="panel-head"><div><span className="eyebrow">{t("operations")}</span><h3>{t("maintenance")}</h3></div><span className="count">{maintenance.length} intervention(s)</span></div><form className="data-form" onSubmit={addMaintenance}><select required value={newMaintenance.property_id} onChange={e => setNewMaintenance({ ...newMaintenance, property_id: e.target.value })}><option value="">Choisir un bien</option>{properties.map(property => <option key={property.id} value={property.id}>{property.name}</option>)}</select><select value={newMaintenance.assigned_user_id} onChange={e => setNewMaintenance({ ...newMaintenance, assigned_user_id: e.target.value })}><option value="">Responsable (optionnel)</option>{members.filter(member => member.is_active).map(member => <option key={member.user_id} value={member.user_id}>Membre #{member.user_id} · {member.role}</option>)}</select><input required placeholder="Titre de l’intervention" value={newMaintenance.title} onChange={e => setNewMaintenance({ ...newMaintenance, title: e.target.value })} /><input type="date" value={newMaintenance.due_date} onChange={e => setNewMaintenance({ ...newMaintenance, due_date: e.target.value })} /><input type="number" min="0" step="0.01" placeholder="Coût estimé EUR" value={newMaintenance.estimated_cost} onChange={e => setNewMaintenance({ ...newMaintenance, estimated_cost: e.target.value })} /><button className="primary-button">Créer l’intervention</button></form><div className="property-list">{maintenance.map(item => <div className="property-row" key={item.id}><div className="property-icon">⚒</div><div className="property-info"><strong>{item.title}</strong><span>{item.status} · échéance {item.due_date || "non définie"} · {item.assigned_user_id ? `Responsable #${item.assigned_user_id}` : "Non assignée"}</span></div><div className="property-area">{money.format(item.estimated_cost)}</div>{item.status !== "completed" && <button className="secondary-button" onClick={() => completeMaintenance(item)}>Terminer</button>}</div>)}</div></section>}

          {section === "loans" && <section className="panel standalone-panel"><div className="panel-head"><div><span className="eyebrow">HOME</span><h3>{t("homeLoans")}</h3></div><span className="count">{loans.length} crédit(s)</span></div><form className="data-form" onSubmit={addLoan}><select required value={newLoan.property_id} onChange={e => setNewLoan({ ...newLoan, property_id: e.target.value })}><option value="">Choisir un bien</option>{properties.map(property => <option key={property.id} value={property.id}>{property.name}</option>)}</select><input required placeholder="Nom du crédit" value={newLoan.name} onChange={e => setNewLoan({ ...newLoan, name: e.target.value })} /><input placeholder="Prêteur" value={newLoan.lender} onChange={e => setNewLoan({ ...newLoan, lender: e.target.value })} /><input required type="number" min="0" step="0.01" placeholder="Capital initial EUR" value={newLoan.principal} onChange={e => setNewLoan({ ...newLoan, principal: e.target.value })} /><input type="number" min="0" step="0.01" placeholder="Capital restant dû EUR" value={newLoan.outstanding_principal} onChange={e => setNewLoan({ ...newLoan, outstanding_principal: e.target.value })} /><input type="number" min="0" step="0.01" placeholder="Mensualité EUR" value={newLoan.monthly_payment} onChange={e => setNewLoan({ ...newLoan, monthly_payment: e.target.value })} /><button className="primary-button">Enregistrer le crédit</button></form><div className="property-list">{loans.map(loan => <div className="property-row" key={loan.id}><div className="property-icon">⌁</div><div className="property-info"><strong>{loan.name}</strong><span>{loan.lender || "Prêteur non renseigné"} · {loan.status}</span></div><div className="property-area">{money.format(loan.outstanding_principal)}</div></div>)}</div></section>}

          {section === "leases" && (() => {
            const query = leaseSearch.trim().toLowerCase();
            const visibleLeases = leases.filter(lease => (!query || `${lease.tenant_name} ${lease.tenant_email}`.toLowerCase().includes(query)) && (leaseStatusFilter === "all" || lease.status === leaseStatusFilter));
            const monthlyTotal = visibleLeases.filter(lease => lease.status === "active").reduce((total, lease) => total + lease.monthly_rent, 0);
            const selectedIndexationLease = leases.find(lease => lease.id === Number(indexationDraft.lease_id));
            const indexationPreview = selectedIndexationLease && Number(indexationDraft.old_index) > 0 && Number(indexationDraft.new_index) > 0
              ? Math.round(selectedIndexationLease.monthly_rent * Number(indexationDraft.new_index) / Number(indexationDraft.old_index) * 100) / 100
              : null;
            return <section className="panel standalone-panel">
              <div className="panel-head"><div><span className="eyebrow">HOME</span><h3>{t("rentalManagement")}</h3></div><span className="count">{visibleLeases.length}/{leases.length} · {money.format(monthlyTotal)}/mois actif</span></div>
              <div className="analysis-grid"><Metric label="Baux actifs" value={visibleLeases.filter(lease => lease.status === "active").length} note="dans le filtre courant" icon="⌂" /><Metric label="Loyer mensuel" value={money.format(monthlyTotal)} note="hors baux terminés" icon="€" /></div>
              <form className="data-form" onSubmit={addLease}><select value={leasePropertyType} onChange={e => { setLeasePropertyType(e.target.value); setNewLease({ ...newLease, property_id: "" }); }}><option value="">Tous les types de biens</option>{Array.from(new Set(properties.map(property => property.property_type).filter(Boolean))).sort().map(propertyType => <option key={propertyType} value={propertyType}>{propertyType}</option>)}</select><select required value={newLease.property_id} onChange={e => setNewLease({ ...newLease, property_id: e.target.value })}><option value="">Choisir un bien</option>{properties.filter(property => !leasePropertyType || property.property_type === leasePropertyType).map(property => <option key={property.id} value={property.id}>{property.name} · {property.property_type}</option>)}</select><input required placeholder="Nom du locataire" value={newLease.tenant_name} onChange={e => setNewLease({ ...newLease, tenant_name: e.target.value })} /><input type="email" placeholder="Email du locataire" value={newLease.tenant_email} onChange={e => setNewLease({ ...newLease, tenant_email: e.target.value })} /><input required type="number" min="0.01" step="0.01" placeholder="Loyer mensuel EUR" value={newLease.monthly_rent} onChange={e => setNewLease({ ...newLease, monthly_rent: e.target.value })} /><input required type="date" value={newLease.start_date} onChange={e => setNewLease({ ...newLease, start_date: e.target.value })} /><input type="date" value={newLease.end_date} onChange={e => setNewLease({ ...newLease, end_date: e.target.value })} /><button className="primary-button">Enregistrer le bail</button></form>
              <div className="property-filters"><input placeholder="Rechercher un locataire…" value={leaseSearch} onChange={e => setLeaseSearch(e.target.value)} /><select aria-label="Filtrer par statut" value={leaseStatusFilter} onChange={e => setLeaseStatusFilter(e.target.value)}><option value="all">Tous les statuts</option><option value="active">Actifs</option><option value="draft">Brouillons</option><option value="ended">Terminés</option><option value="terminated">Résiliés</option></select></div>
              <form className="data-form inline-form" onSubmit={generateRentCharges}><input required type="date" aria-label="Mois des appels de loyer" value={chargeGeneration.period_start} onChange={e => setChargeGeneration({ ...chargeGeneration, period_start: e.target.value })} /><input required type="number" min="1" max="28" aria-label="Jour d’échéance" value={chargeGeneration.due_day} onChange={e => setChargeGeneration({ ...chargeGeneration, due_day: e.target.value })} /><button className="secondary-button" type="submit">Générer les appels de loyer</button></form>
              <form className="data-form inline-form" onSubmit={indexLeaseRent}><select required aria-label="Bail à indexer" value={indexationDraft.lease_id} onChange={e => setIndexationDraft({ ...indexationDraft, lease_id: e.target.value })}><option value="">Bail à indexer</option>{leases.filter(lease => lease.status === "active").map(lease => <option key={lease.id} value={lease.id}>{lease.tenant_name} · {money.format(lease.monthly_rent)}/mois</option>)}</select><input required type="number" min="0.01" step="0.001" placeholder="Indice ancien" value={indexationDraft.old_index} onChange={e => setIndexationDraft({ ...indexationDraft, old_index: e.target.value })} /><input required type="number" min="0.01" step="0.001" placeholder="Indice nouveau" value={indexationDraft.new_index} onChange={e => setIndexationDraft({ ...indexationDraft, new_index: e.target.value })} /><input required type="date" value={indexationDraft.effective_date} onChange={e => setIndexationDraft({ ...indexationDraft, effective_date: e.target.value })} />{indexationPreview !== null && <span className="status-badge">Aperçu : {money.format(indexationPreview)}/mois</span>}<button className="secondary-button" type="submit">Appliquer l’indexation</button></form>
              <div className="property-list">{visibleLeases.map(lease => { const property = properties.find(item => item.id === lease.property_id); return <div className="property-row" key={lease.id}><div className="property-icon">⌂</div><div className="property-info"><strong>{lease.tenant_name}</strong><span>{property?.name || "Bien inconnu"} · {lease.tenant_email || "Email non renseigné"} · {formatDate(lease.start_date)} → {formatDate(lease.end_date)}</span></div><span className="status-badge">{lease.status}</span><div className="property-area">{money.format(lease.monthly_rent)} <button className="secondary-button" type="button" onClick={() => setEditingLease({ ...lease })}>Modifier</button><button className="secondary-button danger-button" type="button" onClick={() => deleteLease(lease)}>Supprimer</button></div></div>; })}</div>
              {editingLease && <form className="data-form inline-form" onSubmit={updateLease}><input required value={editingLease.tenant_name} onChange={e => setEditingLease({ ...editingLease, tenant_name: e.target.value })} /><input type="email" value={editingLease.tenant_email} onChange={e => setEditingLease({ ...editingLease, tenant_email: e.target.value })} /><input required type="number" min="0.01" step="0.01" value={editingLease.monthly_rent} onChange={e => setEditingLease({ ...editingLease, monthly_rent: Number(e.target.value) })} /><input required type="date" value={editingLease.start_date} onChange={e => setEditingLease({ ...editingLease, start_date: e.target.value })} /><input type="date" value={editingLease.end_date || ""} onChange={e => setEditingLease({ ...editingLease, end_date: e.target.value || null })} /><select value={editingLease.status} onChange={e => setEditingLease({ ...editingLease, status: e.target.value })}><option value="draft">Brouillon</option><option value="active">Actif</option><option value="ended">Terminé</option><option value="terminated">Résilié</option></select><button className="primary-button" type="submit">{t("save")}</button><button className="secondary-button" type="button" onClick={() => setEditingLease(null)}>Annuler</button></form>}
            </section>;
          })()}

          {section === "portal" && portalOverview && <section className="panel standalone-panel">
            <div className="panel-head"><div><span className="eyebrow">PORTAIL</span><h3>Situation locative</h3></div><span className="count">{portalOverview.summary.lease_count} bail(aux)</span></div>
            <div className="analysis-grid"><Metric label="Total appelé" value={money.format(portalOverview.summary.billed_total)} note="Appels non annulés" icon="€" /><Metric label="Encaissé" value={money.format(portalOverview.summary.paid_total)} note="Paiements confirmés" icon="✓" /><Metric label="Solde restant" value={money.format(portalOverview.summary.outstanding_total)} note="À suivre" icon="!" /></div>
            <div className="property-list">{portalOverview.charges.map(charge => <div className="property-row" key={charge.id}><div className="property-icon">⌂</div><div className="property-info"><strong>{charge.period_start} → {charge.period_end}</strong><span>{charge.status} · Quittance {charge.receipt_number || "en préparation"}</span></div><div className="property-area">{money.format(charge.total_amount)}</div></div>)}</div>
            <div className="portal-requests">
              <div className="panel-head"><div><span className="eyebrow">{t("portalRequests")}</span><h3>{t("portalRequests")}</h3></div><span className="count">{portalRequests.length}</span></div>
              <p className="analysis-note">{portalOverview.role === "owner" ? t("portalRequestOwnerIntro") : t("portalRequestTenantIntro")}</p>
              {portalOverview.role !== "owner" && <form className="data-form portal-request-form" onSubmit={addPortalRequest}>
                <select required value={newPortalRequest.property_id} onChange={event => setNewPortalRequest({ ...newPortalRequest, property_id: event.target.value })} aria-label={t("portalRequestProperty")}>
                  <option value="">{t("portalRequestProperty")}</option>
                  {portalOverview.properties.map(property => <option key={property.id} value={property.id}>{property.name}{property.city ? ` · ${property.city}` : ""}</option>)}
                </select>
                <select value={newPortalRequest.category} onChange={event => setNewPortalRequest({ ...newPortalRequest, category: event.target.value as ServiceRequestCategory })} aria-label={t("portalRequestCategory")}>
                  <option value="maintenance">{t("requestCategoryMaintenance")}</option><option value="plumbing">{t("requestCategoryPlumbing")}</option><option value="electrical">{t("requestCategoryElectrical")}</option><option value="heating">{t("requestCategoryHeating")}</option><option value="water_damage">{t("requestCategoryWaterDamage")}</option><option value="access">{t("requestCategoryAccess")}</option><option value="other">{t("requestCategoryOther")}</option>
                </select>
                <select value={newPortalRequest.priority} onChange={event => setNewPortalRequest({ ...newPortalRequest, priority: event.target.value as ServiceRequestPriority })} aria-label={t("portalRequestPriority")}>
                  <option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option><option value="urgent">Urgent</option>
                </select>
                <input required placeholder={t("portalRequestTitle")} value={newPortalRequest.title} onChange={event => setNewPortalRequest({ ...newPortalRequest, title: event.target.value })} />
                <textarea required className="portal-request-description" placeholder={t("portalRequestDescription")} value={newPortalRequest.description} onChange={event => setNewPortalRequest({ ...newPortalRequest, description: event.target.value })} />
                <button className="primary-button" type="submit">{t("portalRequestSubmit")}</button>
              </form>}
              {portalRequests.length === 0 ? <div className="empty portal-request-empty"><strong>{t("portalRequestEmpty")}</strong></div> : <div className="portal-request-list">
                {portalRequests.map(request => <div className="portal-request-row" key={request.id}>
                  <div className="property-icon">!</div>
                  <div className="property-info"><strong>{request.title}</strong><span>{requestCategoryLabels[request.category]} · {request.priority} · {new Date(request.created_at).toLocaleDateString(locale)}</span>{request.description && <small>{request.description}</small>}</div>
                  {portalOverview.role === "owner" ? <select className="portal-request-status" value={request.status} onChange={event => updatePortalRequestStatus(request, event.target.value as ServiceRequestStatus)} aria-label={`${t("portalRequestStatus")} ${request.title}`}><option value="open">Open</option><option value="in_progress">In progress</option><option value="resolved">Resolved</option><option value="closed">Closed</option></select> : <span className="status-badge">{request.status.replace("_", " ")}</span>}
                </div>)}
              </div>}
            </div>
          </section>}
          {section === "scenarios" && <section className="panel standalone-panel">
            <div className="panel-head"><div><span className="eyebrow">{brand === "BUSINESS" ? "BUSINESS" : "HOME"}</span><h3>Simulateur de décision immobilière</h3></div><span className="count">Cockpit de décision</span></div>
            <div className="scenario-assumptions" role="note"><strong>Hypothèses de calcul</strong><span>Les coûts récurrents sont exprimés par an. Les coûts de mise en œuvre et de transition sont ponctuels. Les résultats utilisent la devise <b>{currency}</b> et l’horizon indiqué en mois.</span></div>
            <form className="scenario-form" onSubmit={compareScenarios}>
              <div className="scenario-card-grid">
                {scenarioDrafts.map((scenario, index) => <fieldset className="scenario-card" key={scenario.name}>
                  <legend><span className="scenario-card-index">{String(index + 1).padStart(2, "0")}</span><span>{scenario.name}</span></legend>
                  <div className="scenario-group">
                    <div className="scenario-group-heading"><strong>Coûts récurrents</strong><span>par an · {currency}</span></div>
                    <label>Référence annuelle<input required type="number" min="0" step="0.01" aria-label={`${scenario.name} - coût annuel récurrent de référence`} value={scenario.reference_cost} onChange={event => setScenarioDrafts(scenarioDrafts.map((item, current) => current === index ? { ...item, reference_cost: event.target.value } : item))} /></label>
                    <label>Estimé annuel<input required type="number" min="0" step="0.01" aria-label={`${scenario.name} - coût annuel récurrent estimé`} value={scenario.estimated_cost} onChange={event => setScenarioDrafts(scenarioDrafts.map((item, current) => current === index ? { ...item, estimated_cost: event.target.value } : item))} /></label>
                  </div>
                  <div className="scenario-group">
                    <div className="scenario-group-heading"><strong>Coûts ponctuels</strong><span>à l’engagement · {currency}</span></div>
                    <label>Mise en œuvre<input type="number" min="0" step="0.01" aria-label={`${scenario.name} - coût ponctuel de mise en œuvre`} value={scenario.implementation_cost} onChange={event => setScenarioDrafts(scenarioDrafts.map((item, current) => current === index ? { ...item, implementation_cost: event.target.value } : item))} /></label>
                    <label>Transition<input type="number" min="0" step="0.01" aria-label={`${scenario.name} - coût ponctuel de transition`} value={scenario.transition_cost} onChange={event => setScenarioDrafts(scenarioDrafts.map((item, current) => current === index ? { ...item, transition_cost: event.target.value } : item))} /></label>
                  </div>
                  <div className="scenario-group scenario-horizon">
                    <div className="scenario-group-heading"><strong>Horizon d’analyse</strong><span>durée de projection</span></div>
                    <label>Durée<input required type="number" min="1" max="240" aria-label={`${scenario.name} - horizon d’analyse en mois`} value={scenario.analysis_months} onChange={event => setScenarioDrafts(scenarioDrafts.map((item, current) => current === index ? { ...item, analysis_months: event.target.value } : item))} /><small>mois</small></label>
                  </div>
                </fieldset>)}
              </div>
              <button className="primary-button" type="submit">Comparer les scénarios</button>
            </form>
            {scenarioResults.length > 0 && <div className="scenario-results">
              <div className="scenario-results-heading"><div><span className="eyebrow">LECTURE DES RÉSULTATS</span><h4>Scénarios classés par économie nette</h4></div><span>Horizon propre à chaque scénario</span></div>
              {scenarioResults.slice().sort((a, b) => b.net_saving - a.net_saving).map((result, index) => {
                const favorable = result.net_saving >= 0;
                return <article className={`scenario-result-card ${favorable ? "favorable" : "not-favorable"}`} key={result.name}>
                  <div className="scenario-rank" aria-label={`Rang ${index + 1}`}>#{index + 1}</div>
                  <div className="scenario-result-main"><div className="scenario-result-title"><strong>{result.name}</strong><span className={`scenario-status ${favorable ? "favorable" : "not-favorable"}`}>{favorable ? "Favorable" : "Non favorable"}</span></div><span className="scenario-result-horizon">Projection sur {result.analysis_months} mois</span></div>
                  <div className="scenario-result-metric"><span>Économie brute</span><strong>{money.format(result.gross_saving)}</strong></div>
                  <div className="scenario-result-metric"><span>Économie nette</span><strong>{money.format(result.net_saving)}</strong></div>
                  <div className="scenario-result-metric"><span>Retour sur investissement</span><strong>{result.payback_months === null ? "—" : `${result.payback_months.toFixed(1)} mois`}</strong></div>
                  <button className="secondary-button" type="button" onClick={() => saveScenario(result.name)}>Enregistrer</button>
                </article>;
              })}
            </div>}
          </section>}
          {section === "comparators" && <section className="panel standalone-panel"><div className="panel-head"><div><span className="eyebrow">HOME</span><h3>Comparateurs d’assurance et d’énergie</h3></div></div><h4>Assurance</h4><form className="data-form" onSubmit={event => compareOffers("insurance", event)}>{insuranceOffers.map((offer, index) => <div className="scenario-row" key={offer.provider}><input required placeholder="Assureur" value={offer.provider} onChange={event => setInsuranceOffers(insuranceOffers.map((item, current) => current === index ? { ...item, provider: event.target.value } : item))} /><input required type="number" min="0" step="0.01" placeholder="Prime annuelle" value={offer.annual_premium} onChange={event => setInsuranceOffers(insuranceOffers.map((item, current) => current === index ? { ...item, annual_premium: event.target.value } : item))} /><input type="number" min="0" step="0.01" placeholder="Franchise" value={offer.deductible} onChange={event => setInsuranceOffers(insuranceOffers.map((item, current) => current === index ? { ...item, deductible: event.target.value } : item))} /><input type="number" min="0" max="10" step="0.1" placeholder="Sinistres attendus" value={offer.expected_claims} onChange={event => setInsuranceOffers(insuranceOffers.map((item, current) => current === index ? { ...item, expected_claims: event.target.value } : item))} /><input type="number" min="0" max="100" placeholder="Couverture /100" value={offer.coverage_score} onChange={event => setInsuranceOffers(insuranceOffers.map((item, current) => current === index ? { ...item, coverage_score: event.target.value } : item))} /></div>)}<button className="primary-button">Comparer les assurances</button></form>{insuranceResults.length > 0 && <div className="property-list">{insuranceResults.map(result => <div className="property-row" key={result.provider}><div className="property-icon">✓</div><div className="property-info"><strong>{result.provider}</strong><span>Coût première année · couverture {result.coverage_score}/100</span></div><div className="property-area">{money.format(result.first_year_cost)}</div></div>)}</div>}<h4>Énergie</h4><form className="data-form" onSubmit={event => compareOffers("energy", event)}>{energyOffers.map((offer, index) => <div className="scenario-row" key={offer.provider}><input required placeholder="Fournisseur" value={offer.provider} onChange={event => setEnergyOffers(energyOffers.map((item, current) => current === index ? { ...item, provider: event.target.value } : item))} /><input required type="number" min="0" step="0.01" placeholder="Coût annuel" value={offer.annual_cost} onChange={event => setEnergyOffers(energyOffers.map((item, current) => current === index ? { ...item, annual_cost: event.target.value } : item))} /><input type="number" min="0" step="0.01" placeholder="Mise en service" value={offer.setup_cost} onChange={event => setEnergyOffers(energyOffers.map((item, current) => current === index ? { ...item, setup_cost: event.target.value } : item))} /><input type="number" min="0" max="100" placeholder="Renouvelable /100" value={offer.renewable_score} onChange={event => setEnergyOffers(energyOffers.map((item, current) => current === index ? { ...item, renewable_score: event.target.value } : item))} /></div>)}<button className="primary-button">Comparer l’énergie</button></form>{energyResults.length > 0 && <div className="property-list">{energyResults.map(result => <div className="property-row" key={result.provider}><div className="property-icon">⚡</div><div className="property-info"><strong>{result.provider}</strong><span>Coût première année · renouvelable {result.renewable_score}/100</span></div><div className="property-area">{money.format(result.first_year_cost)}</div></div>)}</div>}<p className="analysis-note">Ces comparaisons sont indicatives et ne constituent ni un conseil en assurance ni un conseil énergétique réglementé.</p></section>}

          {section === "agency" && <section className="panel standalone-panel"><div className="panel-head"><div><span className="eyebrow">AGENCY CRM</span><h3>Contacts et opportunités</h3></div><span className="count">{agencyContacts.length} contact(s) · {agencyOpportunities.length} opportunité(s)</span></div>{agencyDashboard && <div className="analysis-grid agency-kpi-grid"><Metric label="Pipeline ouvert" value={money.format(agencyDashboard.pipeline_amount)} note={`${agencyDashboard.open_opportunity_count} opportunité(s)`} icon="↗" /><Metric label="Pipeline pondéré" value={money.format(agencyDashboard.weighted_pipeline)} note="Prévision selon probabilité" icon="◒" /><Metric label="Mandats actifs" value={agencyDashboard.active_mandate_count} note={`${agencyDashboard.draft_mandate_count} brouillon(s)`} icon="▣" />          <Metric label="Contacts actifs" value={agencyDashboard.active_contact_count} note={`${agencyDashboard.contact_count} contact(s) au total`} icon="◎" /><Metric label="Taux de conversion" value={agencyDashboard.conversion_rate === null ? "—" : `${agencyDashboard.conversion_rate}%`} note={`${agencyDashboard.won_count} opportunité(s) gagnée(s)`} icon="✓" /></div>} {agencyAnalytics && <div className="analysis-grid"><Metric label="Visites réalisées" value={agencyAnalytics.visits.completed} note={`${agencyAnalytics.visits.no_show_rate}% de no-show`} icon="◉" /><Metric label="Publications réussies" value={agencyAnalytics.listings.published_publications} note={`${agencyAnalytics.listings.publication_success_rate}% de succès`} icon="▣" /><Metric label="Tâches en retard" value={agencyAnalytics.operations.overdue_tasks} note={`${agencyAnalytics.operations.open_tasks} ouvertes`} icon="!" /></div>} {agencyActionPlan && <div className="action-plan"><div className="panel-head"><strong>Plan d'action</strong><span className="count">{agencyActionPlan.overdue_count} en retard · {agencyActionPlan.count} à traiter</span></div>{agencyActionPlan.actions.slice(0, 5).map(action => <div className="action-plan-row" key={`${action.kind}-${action.resource_id}`}><span className={`action-plan-status ${action.status}`}>{action.status === "overdue" ? "!" : "→"}</span><div><strong>{action.title}</strong><small>{action.kind} · {action.due_date}{action.detail ? ` · ${action.detail}` : ""}</small></div></div>)}</div>} {agencyDashboard && <div className="agency-stage-summary"><strong>Répartition du pipeline</strong>{Object.entries(agencyDashboard.stage_counts).map(([stage, count]) => <span key={stage}><b>{count}</b> {stage}</span>)}</div>}<form className="data-form" onSubmit={addAgencyContact}><input required placeholder="Nom du contact" value={newAgencyContact.full_name} onChange={e => setNewAgencyContact({ ...newAgencyContact, full_name: e.target.value })} /><input type="email" placeholder="Email" value={newAgencyContact.email} onChange={e => setNewAgencyContact({ ...newAgencyContact, email: e.target.value })} /><input placeholder="Téléphone" value={newAgencyContact.phone} onChange={e => setNewAgencyContact({ ...newAgencyContact, phone: e.target.value })} /><select value={newAgencyContact.contact_type} onChange={e => setNewAgencyContact({ ...newAgencyContact, contact_type: e.target.value })}><option value="prospect">Prospect</option><option value="client">Client</option><option value="owner">Propriétaire</option></select><input placeholder="Source" value={newAgencyContact.source} onChange={e => setNewAgencyContact({ ...newAgencyContact, source: e.target.value })} /><button className="primary-button">Ajouter le contact</button></form><div className="property-list">{agencyContacts.map(contact => <div className="property-row" key={contact.id}><div className="property-icon">◎</div><div className="property-info"><strong>{contact.full_name}</strong><span>{contact.contact_type} · {contact.email || "Email non renseigné"} · {contact.phone || "Téléphone non renseigné"}</span></div><div className="property-area">{contact.status}</div></div>)}</div><h4>Nouvelle opportunité</h4><form className="data-form" onSubmit={addAgencyOpportunity}><input required placeholder="Titre" value={newAgencyOpportunity.title} onChange={e => setNewAgencyOpportunity({ ...newAgencyOpportunity, title: e.target.value })} /><select value={newAgencyOpportunity.contact_id} onChange={e => setNewAgencyOpportunity({ ...newAgencyOpportunity, contact_id: e.target.value })}><option value="">Contact lié</option>{agencyContacts.map(contact => <option key={contact.id} value={contact.id}>{contact.full_name}</option>)}</select><select value={newAgencyOpportunity.property_id} onChange={e => setNewAgencyOpportunity({ ...newAgencyOpportunity, property_id: e.target.value })}><option value="">Bien lié</option>{properties.map(property => <option key={property.id} value={property.id}>{property.name}</option>)}</select><select value={newAgencyOpportunity.stage} onChange={e => setNewAgencyOpportunity({ ...newAgencyOpportunity, stage: e.target.value })}><option value="lead">Lead</option><option value="qualification">Qualification</option><option value="mandate">Mandat</option><option value="negotiation">Négociation</option><option value="won">Gagnée</option></select><input type="number" min="0" step="0.01" placeholder="Montant EUR" value={newAgencyOpportunity.amount} onChange={e => setNewAgencyOpportunity({ ...newAgencyOpportunity, amount: e.target.value })} /><button className="primary-button">Créer l’opportunité</button></form><div className="property-list">{agencyOpportunities.map(item => <div className="property-row" key={item.id}><div className="property-icon">↗</div><div className="property-info"><strong>{item.title}</strong><span>{item.stage} · {item.probability}% · {item.expected_close || "Date non définie"}</span></div><div className="property-area">{item.amount === null ? "—" : money.format(item.amount)}</div></div>)}</div></section>}

          {section === "agency-mandates" && <section className="panel standalone-panel"><div className="panel-head"><div><span className="eyebrow">AGENCY</span><h3>Mandats immobiliers</h3></div><span className="count">{agencyMandates.length} mandat(s)</span></div><form className="data-form" onSubmit={addAgencyMandate}><select required value={newAgencyMandate.property_id} onChange={e => setNewAgencyMandate({ ...newAgencyMandate, property_id: e.target.value })}><option value="">Choisir un bien</option>{properties.map(property => <option key={property.id} value={property.id}>{property.name}</option>)}</select><select value={newAgencyMandate.contact_id} onChange={e => setNewAgencyMandate({ ...newAgencyMandate, contact_id: e.target.value })}><option value="">Propriétaire</option>{agencyContacts.filter(contact => contact.contact_type === "owner" || contact.contact_type === "client").map(contact => <option key={contact.id} value={contact.id}>{contact.full_name}</option>)}</select><select value={newAgencyMandate.mandate_type} onChange={e => setNewAgencyMandate({ ...newAgencyMandate, mandate_type: e.target.value })}><option value="simple">Simple</option><option value="exclusive">Exclusif</option><option value="gestion">Gestion</option></select><select value={newAgencyMandate.status} onChange={e => setNewAgencyMandate({ ...newAgencyMandate, status: e.target.value })}><option value="draft">Brouillon</option><option value="active">Actif</option><option value="expired">Expiré</option></select><input placeholder="Référence" value={newAgencyMandate.reference} onChange={e => setNewAgencyMandate({ ...newAgencyMandate, reference: e.target.value })} /><button className="primary-button">Créer le mandat</button></form><div className="property-list">{agencyMandates.map(mandate => <div className="property-row" key={mandate.id}><div className="property-icon">▣</div><div className="property-info"><strong>{properties.find(property => property.id === mandate.property_id)?.name || `Bien #${mandate.property_id}`}</strong><span>{mandate.mandate_type} · {mandate.status} · {mandate.reference || "Sans référence"}</span></div><div className="property-area">{mandate.fee_percent === null ? "—" : `${mandate.fee_percent}%`}</div></div>)}</div></section>}

          {section === "agency-tasks" && <section className="panel standalone-panel"><div className="panel-head"><div><span className="eyebrow">AGENCY OPERATIONS</span><h3>Relances et tâches commerciales</h3></div><span className="count">{agencyTasks.length} tâche(s) ouverte(s)</span></div><form className="data-form" onSubmit={addAgencyTask}><input required placeholder="Action à réaliser" value={newAgencyTask.title} onChange={e => setNewAgencyTask({ ...newAgencyTask, title: e.target.value })} /><select value={newAgencyTask.contact_id} onChange={e => setNewAgencyTask({ ...newAgencyTask, contact_id: e.target.value })}><option value="">Contact lié</option>{agencyContacts.map(contact => <option key={contact.id} value={contact.id}>{contact.full_name}</option>)}</select><select value={newAgencyTask.opportunity_id} onChange={e => setNewAgencyTask({ ...newAgencyTask, opportunity_id: e.target.value })}><option value="">Opportunité liée</option>{agencyOpportunities.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select><select value={newAgencyTask.mandate_id} onChange={e => setNewAgencyTask({ ...newAgencyTask, mandate_id: e.target.value })}><option value="">Mandat lié</option>{agencyMandates.map(item => <option key={item.id} value={item.id}>{item.reference || `Mandat #${item.id}`}</option>)}</select><select value={newAgencyTask.priority} onChange={e => setNewAgencyTask({ ...newAgencyTask, priority: e.target.value })}><option value="normal">Priorité normale</option><option value="high">Priorité haute</option><option value="low">Priorité basse</option></select><input type="date" value={newAgencyTask.due_date} onChange={e => setNewAgencyTask({ ...newAgencyTask, due_date: e.target.value })} /><button className="primary-button">Planifier la relance</button></form>{agencyTasks.length === 0 ? <div className="empty"><strong>Aucune relance ouverte</strong><span>Planifiez la prochaine action avant de quitter un dossier.</span></div> : <div className="property-list">{agencyTasks.map(task => <div className={`property-row task-${task.priority}`} key={task.id}><div className="property-icon">✓</div><div className="property-info"><strong>{task.title}</strong><span>{task.due_date ? `Échéance ${task.due_date}` : "Sans échéance"} · {task.priority === "high" ? "Priorité haute" : "Priorité normale"}</span></div><div className="property-area">{task.task_type}</div></div>)}</div>}</section>}

          {section === "subscription" && <section className="panel standalone-panel subscription-page">
            <div className="panel-head"><div><span className="eyebrow">COMPTE</span><h3>Abonnement {copy[brand].name}</h3><p className="subscription-intro">Choisissez une offre adaptée à votre portefeuille. Le changement de plan est confirmé par le paiement sécurisé.</p></div><span className="count">{stripePlans.filter(plan => plan.brand === brand).length} offre(s)</span></div>
            <div className="subscription-summary">
              <div className="subscription-current"><span className="eyebrow">PLAN ACTUEL</span><strong>{entitlements?.plan || subscription?.plan || "free"}</strong><span className={`subscription-status ${subscription?.status === "active" ? "active" : ""}`}>{subscription?.status || "trialing"}</span></div>
              <div><span className="eyebrow">PRODUIT</span><strong>{subscription?.product || brand}</strong><small>Organisation {organizationId}</small></div>
              <div><span className="eyebrow">PÉRIODE</span><strong>{subscription?.current_period_end ? new Date(subscription.current_period_end).toLocaleDateString(locale) : "Non définie"}</strong><small>Renouvellement à confirmer dans Stripe</small></div>
            </div>
            {entitlements && <div className="entitlement-summary"><div><strong>Capacités incluses</strong><span>{entitlements.limits.max_properties === null ? "Biens illimités" : `${entitlements.limits.max_properties} biens`}</span><span>{entitlements.limits.max_users === null ? "Utilisateurs illimités" : `${entitlements.limits.max_users} utilisateurs`}</span><span>{entitlements.limits.max_storage_mb === null ? "Stockage illimité" : `${entitlements.limits.max_storage_mb} Mo de stockage`}</span></div>{entitlements.readiness?.limitations?.length ? <div className="subscription-limitations"><strong>À savoir</strong>{entitlements.readiness.limitations.map(limitation => <span key={limitation}>! {limitation}</span>)}</div> : null}</div>}
            <div className="stripe-product-grid">{stripePlans.filter(plan => plan.brand === brand).map(plan => {
              const isCurrent = entitlements?.plan === plan.plan || subscription?.plan === plan.plan;
              const unavailable = plan.custom || !plan.price_id;
              return <article className={`stripe-product-card ${isCurrent ? "current-plan" : ""}`} key={plan.plan}><img src={stripePlanImages[plan.brand.toUpperCase()] || assetUrl("offer-business.jpg")} alt="" loading="lazy" /><div className="stripe-product-shade"></div><div className="stripe-product-copy"><div className="subscription-plan-labels"><small>{plan.brand}</small>{isCurrent && <b>Plan actuel</b>}</div><strong>{plan.name}</strong><span className="subscription-price">{plan.display_price}</span><ul className="stripe-feature-list">{(plan.features || []).map(feature => <li key={feature}>{feature}</li>)}</ul>{plan.limitations?.length ? <div className="subscription-card-note">{plan.limitations[0]}</div> : null}<button className="primary-button" disabled={unavailable || Boolean(billingLoadingPlan)} onClick={() => startCheckout(plan.price_id, plan.plan)}>{billingLoadingPlan === plan.plan ? "Ouverture du paiement…" : plan.custom ? "Nous contacter" : plan.price_id ? (isCurrent ? "Gérer cette offre" : "Choisir cette offre") : "Configuration Stripe requise"}</button></div></article>;
            })}</div>
            <p className="analysis-note">Les offres sans identifiant Stripe sont présentées à titre informatif. Aucun changement de plan n’est enregistré localement sans confirmation du fournisseur de paiement.</p>
          </section>}

          {section === "recommendations" && (() => {
            const query = recommendationSearch.trim().toLowerCase();
            const activeCount = recommendations.filter(item => !["implemented", "dismissed"].includes(item.status)).length;
            const potentialSavings = recommendations
              .filter(item => !["implemented", "dismissed"].includes(item.status))
              .reduce((total, item) => total + (item.potential_saving || 0), 0);
            const visibleRecommendations = recommendations
              .filter(item =>
                (recommendationStatusFilter === "active" ? !["implemented", "dismissed"].includes(item.status) : recommendationStatusFilter === "all" || item.status === recommendationStatusFilter) &&
                (recommendationConfidenceFilter === "all" || item.confidence === recommendationConfidenceFilter) &&
                (!query || `${item.title} ${item.description} ${item.rule}`.toLowerCase().includes(query))
              )
              .sort((left, right) => {
                const confidenceRank = { high: 0, medium: 1, low: 2 } as Record<string, number>;
                return (confidenceRank[left.confidence] ?? 3) - (confidenceRank[right.confidence] ?? 3) || (right.potential_saving || 0) - (left.potential_saving || 0);
              });
            const propertyName = (propertyId: number | null) => properties.find(property => property.id === propertyId)?.name || "Portefeuille global";
            const statusLabel = (status: string) => ({ new: "À traiter", under_review: "En examen", approved: "Validée", implemented: "Implémentée", dismissed: "Écartée" } as Record<string, string>)[status] || status;
            const confidenceLabel = (confidence: string) => ({ high: "Priorité haute", medium: "Priorité moyenne", low: "À confirmer" } as Record<string, string>)[confidence] || confidence;
            return <section className="panel standalone-panel recommendations-page">
              <div className="panel-head"><div><span className="eyebrow">{t("intelligence")}</span><h3>{t("recommendationsSection")}</h3><p className="panel-subtitle">Transformez les signaux de votre portefeuille en actions suivies.</p></div><span className="count">{visibleRecommendations.length}/{recommendations.length}</span></div>
              <div className="recommendation-summary">
                <div><span>À traiter</span><strong>{activeCount}</strong><small>recommandation(s) actives</small></div>
                <div><span>Économies identifiées</span><strong>{money.format(potentialSavings)}</strong><small>potentiel estimé</small></div>
                <div><span>Contrôles actifs</span><strong>{new Set(recommendations.map(item => item.rule)).size}</strong><small>règle(s) métier</small></div>
              </div>
              <div className="recommendation-toolbar">
                <input aria-label="Rechercher une recommandation" placeholder="Rechercher une action ou un sujet…" value={recommendationSearch} onChange={event => setRecommendationSearch(event.target.value)} />
                <select aria-label="Filtrer par statut" value={recommendationStatusFilter} onChange={event => setRecommendationStatusFilter(event.target.value)}><option value="active">À traiter</option><option value="all">Tous les statuts</option><option value="new">Nouvelles</option><option value="under_review">En examen</option><option value="approved">Validées</option><option value="implemented">Implémentées</option><option value="dismissed">Écartées</option></select>
                <select aria-label="Filtrer par priorité" value={recommendationConfidenceFilter} onChange={event => setRecommendationConfidenceFilter(event.target.value)}><option value="all">Toutes les priorités</option><option value="high">Haute</option><option value="medium">Moyenne</option><option value="low">À confirmer</option></select>
              </div>
              {recommendations.length === 0 ? <div className="empty"><strong>Aucune recommandation active</strong><span>Ajoutez des dépenses et des contrats pour lancer les contrôles.</span></div> : visibleRecommendations.length === 0 ? <div className="empty"><strong>Aucun résultat</strong><span>Modifiez les filtres pour afficher d’autres recommandations.</span></div> : <div className="recommendation-list">{visibleRecommendations.map(item => <article className={`recommendation recommendation-card confidence-${item.confidence}`} key={item.id}>
                <div className="recommendation-card-main"><div className="recommendation-card-heading"><span className="recommendation-rule">{item.rule.replace(/_/g, " ")}</span><span className={`recommendation-status status-${item.status}`}>{statusLabel(item.status)}</span></div><h4>{item.title}</h4><p>{item.description}</p><span className="recommendation-context">⌂ {propertyName(item.property_id)} · {confidenceLabel(item.confidence)}</span></div>
                <div className="recommendation-impact"><span>Impact estimé</span><strong>{item.potential_saving > 0 ? money.format(item.potential_saving) : "À chiffrer"}</strong><small>économie potentielle</small></div>
                <div className="recommendation-actions"><button className="secondary-button" disabled={item.status === "under_review"} onClick={() => updateRecommendationStatus(item.id, "under_review")}>Examiner</button><button className="secondary-button" disabled={item.status === "approved"} onClick={() => updateRecommendationStatus(item.id, "approved")}>Valider</button><button className="primary-button" disabled={item.status === "implemented"} onClick={() => updateRecommendationStatus(item.id, "implemented")}>Implémenter</button></div>
              </article>)}</div>}
            </section>;
          })()}

          {section === "alerts" && <section className="panel standalone-panel"><div className="panel-head"><div><span className="eyebrow">{t("alerts")}</span><h3>{t("alertsSection")}</h3></div><span className="count">{alerts.length} alerte(s)</span></div>{alerts.length === 0 ? <div className="empty"><strong>Aucune alerte</strong><span>Les échéances à venir apparaîtront ici.</span></div> : <div className="recommendation-list">{alerts.map((alert, index) => <div className={`recommendation alert-${alert.severity}`} key={`${alert.kind}-${index}`}><strong>{alert.title}</strong><p>{alert.message}</p><small>Échéance : {alert.due_date || "non renseignée"}</small></div>)}</div>}</section>}

          {section === "analysis" && <section className="panel standalone-panel"><div className="panel-head"><div><span className="eyebrow">{t("analysis")}</span><h3>{t("financialAnalysis")}</h3></div></div><div className="analysis-grid"><Metric label={t("monthlyAverage")} value={summary ? money.format(summary.monthly_average) : "—"} note={t("currentPeriod")} icon="€" /><Metric label={t("analyzedExpenses")} value={summary?.expense_count ?? "—"} note={t("recordedLines")} icon="▤" /><Metric label={t("otherCurrencies")} value={summary?.excluded_currency_count ?? "—"} note={t("excluded")} icon="!" /></div><div className="forecast-panel"><div><strong>{t("forecast")}</strong><span>{expenseForecast?.method || t("calculationInProgress")}</span></div><div className="forecast-list">{expenseForecast?.points.map(point => <div className="forecast-row" key={point.month}><span>{new Intl.DateTimeFormat(language === "fr" ? "fr-FR" : "en-US", { month: "long", year: "numeric" }).format(new Date(`${point.month}-02`))}</span><strong>{money.format(point.amount)}</strong></div>)}</div></div><p className="analysis-note">{t("currencyDisclaimer")} {t("forecastDisclaimer")}</p></section>}
          {section.startsWith("brand-") && <section className="panel standalone-panel"><div className="panel-head"><div><span className="eyebrow">{copy[brand].name}</span><h3>{brandNav.find(([key]) => key === section)?.[2]}</h3></div></div><div className="analysis-grid"><Metric label="Dépenses totales" value={summary ? money.format(summary.total_expenses) : "—"} note="Données de l'organisation" icon="€" /><Metric label="Surface suivie" value={summary ? `${summary.total_surface_m2.toLocaleString("fr-FR")} m²` : "—"} note="Patrimoine actif" icon="▦" /><Metric label="Éléments suivis" value={summary?.property_count ?? "—"} note="Biens rattachés" icon="⌂" />{brand !== "HOME" && <Metric label="Énergie suivie" value={energySummary.length} note="Types d'énergie" icon="⚡" />}{brand === "BUSINESS" && <Metric label="Maintenance ouverte" value={maintenance.filter(item => item.status !== "completed").length} note={`${maintenance.length} intervention(s)`} icon="⚒" />}</div>{section === "brand-reports" && executiveReport && <div className="analysis-grid report-grid"><Metric label="Occupation" value={`${executiveReport.occupancy_rate}%`} note="Taux d'occupation" icon="●" /><Metric label="Coût énergie" value={money.format(executiveReport.energy_cost)} note="Énergie consolidée" icon="⚡" /><Metric label="Recommandations" value={executiveReport.pending_recommendation_count} note="À traiter" icon="✧" /><Metric label="Économies potentielles" value={money.format(executiveReport.potential_savings)} note="Recommandations actives" icon="↗" /></div>}{brand !== "HOME" && <div className="property-list energy-list"><div className="panel-head"><div><span className="eyebrow">PERFORMANCE ÉNERGÉTIQUE</span><h3>Consommation par source</h3></div></div>{energySummary.length === 0 ? <div className="empty"><strong>Aucune donnée énergétique</strong><span>Ajoutez des relevés pour suivre la consommation et les coûts.</span></div> : energySummary.map(item => <div className="property-row" key={`${item.energy_type}-${item.unit}`}><div className="property-icon">⚡</div><div className="property-info"><strong>{item.energy_type}</strong><span>{item.total_consumption.toLocaleString("fr-FR")} {item.unit}</span></div><div className="property-area">{money.format(item.total_cost)}</div></div>)}</div>}{brand === "BUSINESS" && <div className="property-list"><div className="panel-head"><div><span className="eyebrow">MULTISITE</span><h3>Comparaison des sites</h3></div></div>{siteDashboard.length === 0 ? <div className="empty"><strong>Aucun site comparable</strong><span>Ajoutez des sites et des biens pour consolider les indicateurs.</span></div> : siteDashboard.map(site => <div className="property-row" key={site.site_id ?? "unassigned"}><div className="property-icon">▦</div><div className="property-info"><strong>{site.site_name}</strong><span>{site.property_count} bien(s) · {site.total_surface_m2.toLocaleString("fr-FR")} m² · {site.total_occupants} occupant(s)</span></div><div className="property-area">{money.format(site.total_expenses)} · {money.format(site.cost_per_m2)}/m² · {money.format(site.cost_per_occupant)}/occupant</div></div>)}</div>}</section>}

          {section === "exports" && <section className="panel standalone-panel"><div className="panel-head"><div><span className="eyebrow">{t("exports")}</span><h3>{t("exportSection")}</h3></div></div><div className="export-grid">{(["properties", "expenses"] as const).map(resource => <div className="export-card" key={resource}><strong>{resource === "properties" ? t("exportProperties") : t("exportExpenses")}</strong><div><button className="primary-button" onClick={() => downloadExport(resource, "csv")}>CSV</button><button className="secondary-button" onClick={() => downloadExport(resource, "xlsx")}>XLSX</button><button className="secondary-button" onClick={() => downloadExport(resource, "pdf")}>PDF</button></div></div>)}</div></section>}

          {section === "settings" && <section className="settings-page">
            <div className="settings-header">
              <div><span className="eyebrow">{t("account")}</span><h3>{t("sessionSettings")}</h3><p>Gérez votre espace de travail, vos préférences et la continuité de service.</p></div>
              <button className="secondary-button" type="button" onClick={() => window.location.reload()}>↻ Actualiser les données</button>
            </div>
            <div className="settings-grid">
              <article className="settings-card settings-card-wide">
                <div className="settings-card-heading"><div><span className="eyebrow">ESPACE DE TRAVAIL</span><h4>Organisation active</h4></div><span className="settings-status">{brand}</span></div>
                <label className="settings-field"><span>Changer d’organisation</span><select value={organizationId} onChange={event => {
                  const target = organizations.find(item => String(item.id) === event.target.value);
                  if (target) { setOrganizationId(String(target.id)); setBrand(target.brand); localStorage.setItem("immopilot_organization", String(target.id)); }
                }}>{organizations.map(item => <option key={item.id} value={item.id}>{item.name} · {item.brand}</option>)}</select></label>
                <div className="settings-meta"><span><strong>Marque</strong>{brand}</span><span><strong>Rôle</strong>{members.find(member => member.organization_id === Number(organizationId) && member.is_active)?.role || "—"}</span><span><strong>Identifiant</strong>{organizationId}</span></div>
              </article>
              <article className="settings-card">
                <div className="settings-card-heading"><div><span className="eyebrow">COMPTE</span><h4>Profil et session</h4></div><span className="settings-icon">◎</span></div>
                <div className="settings-list compact-settings"><p><strong>{t("user")}</strong><span>{userEmail || "—"}</span></p><p><strong>{t("accessControl")}</strong><span>{t("sessionControl")}</span></p></div>
                <button className="secondary-button" type="button" onClick={logout}>{t("logout")}</button>
              </article>
              <article className="settings-card">
                <div className="settings-card-heading"><div><span className="eyebrow">PRÉFÉRENCES</span><h4>Affichage</h4></div><span className="settings-icon">◌</span></div>
                <label className="settings-field"><span>Devise</span><select value={currency} onChange={event => { setCurrency(event.target.value); localStorage.setItem("immopilot_currency", event.target.value); }}><option>EUR</option><option>USD</option><option>GBP</option><option>CHF</option></select></label>
                <label className="settings-field"><span>Langue</span><select value={language} onChange={event => { const next = event.target.value as Language; setLanguage(next); localStorage.setItem("immopilot_language", next); }}><option value="fr">Français</option><option value="en">English</option><option value="nl">Nederlands</option><option value="de">Deutsch</option><option value="es">Español</option><option value="it">Italiano</option><option value="pt">Português</option></select></label>
                <button className="text-button" type="button" onClick={resetPreferences}>Réinitialiser les préférences</button>
              </article>
              <article className="settings-card settings-card-wide">
                <div className="settings-card-heading"><div><span className="eyebrow">DONNÉES</span><h4>Contenu de l’espace actif</h4></div><span className="settings-status neutral">Synchronisé</span></div>
                <div className="settings-data-grid"><div><strong>{properties.length}</strong><span>Biens</span></div><div><strong>{contracts.length}</strong><span>Contrats</span></div><div><strong>{expenses.length}</strong><span>Dépenses</span></div><div><strong>{documents.length}</strong><span>Documents</span></div><div><strong>{members.length}</strong><span>Membres</span></div></div>
                <p className="settings-help">Les données affichées respectent l’organisation et les restrictions de site de votre session.</p>
              </article>
            </div>
            {readiness && <div className="settings-section"><div className="settings-section-heading"><div><span className="eyebrow">EXPLOITATION</span><h4>Contrôles opérationnels</h4></div><span className={`settings-status ${readiness.overall_ready ? "" : "warning-status"}`}>{readiness.overall_ready ? "Prêt" : "Action requise"}</span></div><div className="readiness-list">{Object.values(readiness.checks).map(check => <p key={check.label}><span>{check.ready ? "✓" : "!"} {check.label}</span><b className={check.ready ? "ready-text" : "warning-text"}>{check.ready ? "Prêt" : "À configurer"}</b></p>)}</div></div>}
            {complianceReadiness && <div className="settings-section"><div className="settings-section-heading"><div><span className="eyebrow">CONFORMITÉ</span><h4>Continuité et données personnelles</h4></div><span className={`settings-status ${complianceReadiness.overall_ready ? "" : "warning-status"}`}>{complianceReadiness.overall_ready ? "Validé" : "À compléter"}</span></div><div className="readiness-list compliance-list">{Object.values(complianceReadiness.checks).map(check => <p key={check.label}><span><b className={check.ready ? "ready-text" : "warning-text"}>{check.ready ? "✓" : "!"}</b> {check.label}<small>{check.evidence}</small></span><b className={check.ready ? "ready-text" : "warning-text"}>{check.ready ? "Validé" : "À compléter"}</b></p>)}<small className="readiness-disclaimer">{complianceReadiness.limitations[0]}</small></div></div>}
            <div className="settings-section settings-danger"><div className="settings-section-heading"><div><span className="eyebrow">ZONE SENSIBLE</span><h4>Gestion des données</h4><p>Les actions d’export et de suppression sont définitives ou peuvent contenir des données sensibles.</p></div></div><div className="settings-actions"><button className="secondary-button" onClick={exportPersonalData}>{t("personalData")}</button><button className="secondary-button danger-button" onClick={erasePersonalData}>{t("eraseData")}</button><button className="secondary-button danger-button" onClick={deleteOrganization}>{t("deleteOrganization")}</button></div></div>
          </section>}

          {section === "dashboard" && <><section className="daily-cockpit"><div className="cockpit-head"><div><span className="eyebrow">{copy[brand].name}</span><h3>Votre cockpit quotidien</h3><p>Les prochaines actions utiles pour garder votre patrimoine et votre activité sous contrôle.</p></div><strong>{onboardingProgress}% prêt</strong></div>{readiness && <div className={`readiness-banner ${readiness.overall_ready ? "ready" : "warning"}`}><strong>{readiness.overall_ready ? "Socle opérationnel prêt" : "Configuration à finaliser"}</strong><span>{Object.values(readiness.checks).filter(check => check.ready).length}/{Object.keys(readiness.checks).length} contrôles satisfaits</span><button onClick={() => setSection("settings")}>Voir les contrôles</button></div>}<div className="cockpit-grid"><div className="cockpit-actions">{guidedActions.length === 0 ? <div className="empty"><strong>Tout est sous contrôle</strong><span>Aucune action prioritaire détectée sur votre périmètre.</span></div> : guidedActions.map(action => <button className={`cockpit-action ${action.priority}`} key={`${action.section}-${action.title}`} onClick={() => setSection(action.section)}><span className="cockpit-action-icon">{action.priority === "high" ? "!" : "→"}</span><span><strong>{action.title}</strong><small>{action.detail}</small></span></button>)}</div><div className="cockpit-onboarding"><div className="progress-track"><span style={{ width: `${onboardingProgress}%` }}></span></div>{onboardingSteps.map(step => <button className={`onboarding-step ${step.complete ? "complete" : ""}`} key={step.label} onClick={() => setSection(step.section)}><span>{step.complete ? "✓" : "○"}</span>{step.label}</button>)}</div></div></section><div className="two-col">
            <section className="panel">
              <div className="panel-head"><div><span className="eyebrow">{t("propertySection")}</span><h3>{t("recentProperties")}</h3></div><span className="count">{properties.length} {propertyCountLabel}</span></div>
              {properties.length === 0 ? (
                <div className="empty"><div className="empty-icon">⌂</div><strong>{t("noRecordedProperty")}</strong><span>{brand === "HOME" ? "Commencez par renseigner votre logement principal." : t("apiPropertiesHint")}</span><button className="primary-button" type="button" onClick={() => setSection("new-property")}>{t("addFirstPropertyAction")}</button></div>
              ) : (
                <div className="property-list">{properties.slice(0, 6).map(p =>
                  <div className="property-row" key={p.id}>
                    <div className="property-icon">⌂</div>
                    <div className="property-info"><strong>{p.name}</strong><span>{[p.address, p.city].filter(Boolean).join(", ") || p.property_type} · <span className={`status-badge ${p.status.toLowerCase() === "vacant" ? "vacant" : p.status.toLowerCase() === "archived" ? "archived" : ""}`}>{p.status}</span></span></div>
                    <div className="property-area">{p.surface_m2.toLocaleString("fr-FR")} m²</div>
                    <button className="secondary-button property-edit-button" type="button" onClick={() => openPropertyEditor(p)}>Modifier</button>
                  </div>)}
                </div>
              )}
            </section>
            <section className="panel insight-panel">
              <div className="panel-head"><div><span className="eyebrow">{t("intelligence")}</span><h3>{t("analysisCenter")}</h3></div><span className="sparkle">✧</span></div>
              <div className="insight-card">
                <span className="insight-label">{t("askAssistant")}</span>
                <h4>{t("assistantTitle")}</h4>
                <form className="data-form" onSubmit={askAssistant}>
                  <input value={assistantQuestion} onChange={event => setAssistantQuestion(event.target.value)} aria-label={t("questionAssistant")} />
                  <button className="primary-button">{t("analyze")}</button>
                </form>
                {assistantResponse && <div className="assistant-result"><p>{assistantResponse.answer}</p><small>{t("assistantSources")} : {assistantResponse.sources.join(" · ")}</small>{assistantResponse.missing_data.length > 0 && <small>{t("missingData")} : {assistantResponse.missing_data.join(", ")}</small>}</div>}
                <span className="coming">{t("assistantDisclaimer")}</span>
              </div>
            </section>
          </div></>}
          {editingProperty && <div className="modal-backdrop" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget) closePropertyEditor(); }}>
            <section className="edit-modal" role="dialog" aria-modal="true" aria-labelledby="edit-property-title">
              <div className="panel-head"><div><span className="eyebrow">{t("propertySection")}</span><h3 id="edit-property-title">Modifier le bien</h3></div><button className="modal-close" type="button" aria-label="Fermer" onClick={closePropertyEditor}>×</button></div>
              <form className="data-form edit-property-form" onSubmit={updateProperty}>
                <label>Nom du bien<input required autoFocus value={editingProperty.name} onChange={event => setEditingProperty({ ...editingProperty, name: event.target.value })} /></label>
                <label>Ville<input value={editingProperty.city} onChange={event => setEditingProperty({ ...editingProperty, city: event.target.value })} /></label>
                <label>Adresse<input value={editingProperty.address} onChange={event => setEditingProperty({ ...editingProperty, address: event.target.value })} /></label>
                <label>Type<select value={editingProperty.property_type} onChange={event => setEditingProperty({ ...editingProperty, property_type: event.target.value })}><option>Bureau</option><option>Commerce</option><option>Logement</option><option>Entrepôt</option></select></label>
                <label>Surface (m²)<input required type="number" min="0" value={editingProperty.surface_m2} onChange={event => setEditingProperty({ ...editingProperty, surface_m2: event.target.value })} /></label>
                <label>Statut<select value={editingProperty.status} onChange={event => setEditingProperty({ ...editingProperty, status: event.target.value })}><option value="occupied">Occupé</option><option value="vacant">Vacant</option><option value="archived">Archivé</option></select></label>
                <label>Valeur estimée<input type="number" min="0" step="0.01" value={editingProperty.estimated_value} onChange={event => setEditingProperty({ ...editingProperty, estimated_value: event.target.value })} /></label>
                <label>Pays<input value={editingProperty.country} onChange={event => setEditingProperty({ ...editingProperty, country: event.target.value })} /></label>
                <div className="edit-modal-actions"><button className="secondary-button" type="button" onClick={closePropertyEditor}>Annuler</button><button className="primary-button" type="submit">Enregistrer</button></div>
              </form>
            </section>
          </div>}
          <footer>IMMO-PILOT · MVP · {t("savedData")}</footer>
        </section>
      </main>
    </div>
  );
}

function Metric({ label, value, note, icon }: { label: string; value: string | number; note: string; icon: string }) {
  return <article className="metric-card"><div className="metric-top"><span>{label}</span><i>{icon}</i></div><strong>{value}</strong><small>{note}</small></article>;
}

function AuthLoadingScreen({ message }: { message: string }) {
  return <main className="auth-shell" aria-busy="true">
    <section className="auth-card" role="status" aria-live="polite">
      <p>{message}</p>
    </section>
  </main>;
}

export default function AppWithErrorBoundary() {
  return (
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  );
}

function AuthScreen({
  language, mode, setMode, error, onPasswordAuth, onOAuth
}: {
  language: Language;
  mode: "login" | "register";
  setMode: (mode: "login" | "register") => void;
  error: string;
  onPasswordAuth: (email: string, password: string, signupBrand: "HOME" | "BUSINESS") => void;
  onOAuth: (provider: "google" | "azure") => void;
}) {
  const t = (key: string) => translations[language][key] || translations.en[key] || key;
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [signupBrand, setSignupBrand] = useState<"HOME" | "BUSINESS">("HOME");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onPasswordAuth(email, password, signupBrand);
  };
  return <main className="landing-shell">
    <nav className="landing-nav">
      <div className="landing-logo"><div className="brand-mark">IP</div><div><strong>IMMO-PILOT</strong><span>REAL ESTATE INTELLIGENCE</span></div></div>
      <div className="landing-nav-actions">
        <button className="landing-login" onClick={() => setMode("login")}>{t("signIn")}</button>
        <button className="primary-button" onClick={() => setMode("register")}>{t("createAccount")}</button>
      </div>
    </nav>

    <section className="landing-hero">
      <div className="landing-hero-copy">
        <span className="eyebrow landing-eyebrow">PILOTER · MESURER · DÉCIDER</span>
        <h1>Le cockpit intelligent de votre patrimoine immobilier.</h1>
        <p>IMMO-PILOT centralise vos biens, vos coûts, vos contrats et vos équipes pour transformer chaque donnée immobilière en décision opérationnelle.</p>
        <div className="landing-cta-row">
          <form className="auth-form" onSubmit={submit}>
            <input required type="email" placeholder="Email" value={email} onChange={event => setEmail(event.target.value)} />
            <input required type="password" minLength={8} placeholder="Mot de passe (8 caractères minimum)" value={password} onChange={event => setPassword(event.target.value)} />
            {mode === "register" && <label className="auth-brand-field">{t("signupBrand")}<select value={signupBrand} onChange={event => setSignupBrand(event.target.value as "HOME" | "BUSINESS")}><option value="HOME">{t("signupBrandHome")}</option><option value="BUSINESS">{t("signupBrandBusiness")}</option></select></label>}
            <button className="primary-button landing-cta" type="submit">{mode === "register" ? t("createSpace") : t("signIn")} <span>→</span></button>
          </form>
          <div className="landing-auth-providers">
            <button className="secondary-button" type="button" onClick={() => onOAuth("google")}>Continuer avec Google</button>
            <button className="secondary-button" type="button" onClick={() => onOAuth("azure")}>Continuer avec Microsoft</button>
          </div>
          <button className="landing-text-button" onClick={() => setMode(mode === "register" ? "login" : "register")}>{mode === "register" ? t("alreadyAccount") : t("createAccount")} <span>→</span></button>
        </div>
        {error && <div className="notice error landing-error">{error}</div>}
        <div className="landing-trust"><span><i>✓</i> Données centralisées</span><span><i>✓</i> Isolation par organisation</span><span><i>✓</i> Démarrage guidé</span></div>
      </div>
      <div className="landing-visual">
        <div className="landing-orbit landing-orbit-one"></div><div className="landing-orbit landing-orbit-two"></div>
        <img src={assetUrl("offer-business.jpg")} alt="Gestion immobilière avec IMMO-PILOT" />
        <div className="landing-floating-card landing-floating-card-top"><span className="landing-card-icon">↗</span><div><strong>+18%</strong><small>de visibilité portefeuille</small></div></div>
        <div className="landing-floating-card landing-floating-card-bottom"><span className="status-dot"></span><div><strong>Opérationnel</strong><small>Vos indicateurs sont prêts</small></div></div>
      </div>
    </section>

    <section className="landing-offers">
      <div className="landing-section-heading"><div><span className="eyebrow">UNE PLATEFORME · QUATRE EXPÉRIENCES</span><h2>Un espace adapté à votre réalité immobilière.</h2></div><p>Commencez avec l’offre qui correspond à votre portefeuille et évoluez sans changer d’outil.</p></div>
      <div className="landing-offer-grid">
        {[
          ["PUBLIC", "Patrimoine public", "Piloter les bâtiments, les dépenses et la performance des équipements.", assetUrl("offer-public.jpg")],
          ["BUSINESS", "Immobilier d’entreprise", "Consolider les sites, les coûts, la maintenance et les engagements.", assetUrl("offer-business.jpg")],
          ["HOME", "Patrimoine privé", "Comprendre le budget, les crédits, les locations et la rentabilité.", assetUrl("offer-home.jpg")],
          ["AGENCY", "Agence immobilière", "Développer les contacts, les mandats, les opportunités et les relances.", assetUrl("offer-business.jpg")],
        ].map(([label, title, description, image]) => <article className="landing-offer" key={label}>
          <img src={image} alt="" loading="lazy" /><div className="landing-offer-shade"></div><div className="landing-offer-copy"><small>{label}</small><h3>{title}</h3><p>{description}</p></div>
        </article>)}
      </div>
    </section>

    <section className="landing-benefits">
      <div className="landing-benefit"><span>01</span><div><h3>Une vision fiable</h3><p>Retrouvez les données essentielles de votre portefeuille dans un tableau de bord lisible et actionnable.</p></div></div>
      <div className="landing-benefit"><span>02</span><div><h3>Des opérations maîtrisées</h3><p>Suivez les contrats, les alertes, la maintenance et les demandes sans perdre le fil.</p></div></div>
      <div className="landing-benefit"><span>03</span><div><h3>Des décisions argumentées</h3><p>Comparez les coûts, simulez des scénarios et partagez des indicateurs compréhensibles.</p></div></div>
    </section>

    <section className="landing-bottom-cta">
      <div><span className="eyebrow landing-eyebrow">VOTRE PROCHAIN DÉCIDEUR</span><h2>Votre patrimoine mérite mieux qu’un tableur dispersé.</h2><p>Créez votre espace sécurisé et explorez IMMO-PILOT avec vos premières données de démonstration.</p></div>
      <button className="primary-button landing-cta" onClick={() => setMode("register")}>{t("createDemo")} <span>→</span></button>
    </section>
    <footer className="landing-footer"><span>IMMO-PILOT · Real Estate Intelligence</span><span>Une base claire pour des décisions immobilières durables.</span></footer>
  </main>;
}
