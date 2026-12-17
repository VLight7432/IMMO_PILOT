# Migration vers Supabase Auth

Le frontend utilise désormais Supabase Auth. Le backend conserve une session
API locale courte après validation du JWT Supabase, ce qui préserve les règles
d’organisation, de site et de révocation existantes.

## Variables frontend

Configurer dans l’environnement Vite et dans les variables GitHub Pages :

```text
VITE_SUPABASE_URL=https://<project-ref>.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=<publishable-key>
```

La clé publishable/anon peut être utilisée dans le navigateur. Ne jamais y
placer `SUPABASE_SERVICE_ROLE_KEY` ou un secret PostgreSQL.

## Fournisseurs sociaux

Dans Supabase Dashboard → Authentication → Providers :

1. Activer **Google** et enregistrer l’URL de callback affichée par Supabase
   dans Google Cloud Console.
2. Activer **Azure (Microsoft)** et enregistrer la même URL dans Microsoft Entra
   ID, avec les comptes personnels et professionnels nécessaires.
3. Ajouter l’URL GitHub Pages et l’URL locale dans Authentication → URL
   Configuration.

Le frontend utilise `google` et `azure` comme identifiants de fournisseur.
L’adresse de redirection est l’URL de base de l’application, avec son éventuel
préfixe GitHub Pages.

## Comptes existants

Les comptes Auth0 ne récupèrent pas automatiquement leurs mots de passe dans
Supabase Auth. Pour le pilote, demander une réinitialisation de mot de passe ou
réinviter chaque utilisateur. Vérifier ensuite que l’adresse e-mail est
confirmée et que le compte est bien synchronisé dans la table applicative
`users` lors du premier appel API.

## Validation minimale

- connexion et inscription par email/mot de passe ;
- connexion Google ;
- connexion Microsoft/Outlook ;
- expiration et renouvellement du JWT ;
- création de l’organisation au premier appel ;
- logout et révocation de la session API ;
- isolation entre deux organisations.

