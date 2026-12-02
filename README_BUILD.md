# Sales and Inventory System (SIS) - Stage 3: reports, expenses, backup (includes Stages 1 and 2)

## What is in this stage
- `accounts`  - custom user with three roles (Owner/Admin, Sales Staff, Store Keeper), login, first-run setup
- `core`      - shop settings, activity log, dashboard
- `inventory` - categories, suppliers, products, stock movements, stock rules (`services.py`)
- `sales`     - customers, sales, returns, credit repayments, expenses, sales rules (`services.py`)
- Admin site at /admin/ for entering test data

Stock only changes through `inventory/services.py` and `sales/services.py`, so every change is recorded in a stock movement and the activity log.

## Run it (Windows)
1. Copy everything from this folder into your project folder (next to `venv`).
2. Open a terminal there and activate the environment:
       venv\Scripts\activate
3. Create the database tables (first time only):
       python manage.py makemigrations accounts core inventory sales
       python manage.py migrate
4. Run the tests - all of them should pass:
       python manage.py test
5. Start the server:
       python manage.py runserver
6. Open http://127.0.0.1:8000/ - the first-run page asks for the shop name and owner account.

Data is stored in the `data` folder (`db.sqlite3`). Delete that folder to start fresh.

## If something fails
Copy the full error text and send it back.


## Stage 2 - what was added
- Products: list with search and low-stock / expiring filters, add and edit (owner), opening stock when adding
- Categories and suppliers (owner, store keeper)
- Stock in, stock adjustments (reason required) and stock history (owner, store keeper)
- Sales screen: search by name or scan a barcode, discount, cash / mobile money / card / credit, receipt
- Printable receipt (80 mm style), sales history, void sale and returns (owner only)
- Customers with credit balances and repayments
- Menus change with the user's role. Buying prices and profit are only shown to the owner.

## Updating from Stage 1 (no new migrations needed)
1. Copy the new files over your project folder and choose "Replace the files in the destination".
2. Stop the server (Ctrl+C), then run:
       python manage.py test
       python manage.py runserver --noreload
3. Create a Sales Staff and a Store Keeper user in /admin/ (Users > Add, then set Role) to try each menu.


## Stage 3 - what was added (owner only, under the "Manage" menu)
- Sales report: today / yesterday / this week / this month / custom dates, with revenue, cost of goods, gross profit, expenses, net profit, payment methods, day by day, best-selling and slow-moving products
- Stock report: stock value (cost and selling price), reorder list, expired and expiring items
- Credit report: customers who owe money
- Export to CSV (opens in Excel) and Print / Save as PDF on every report
- Expenses: record rent, transport, electricity and so on; they reduce net profit
- Activity log page, and Shop settings (name, address, phone, currency, receipt footer, expiry warning days)
- Backup and restore: download a backup, save one to the backups folder, restore from a file (a safety copy is made first)

## Updating from Stage 2 (no new migrations needed)
1. Copy the new files over your project folder and choose "Replace the files in the destination".
2. Stop the server (Ctrl+C), then run:
       python manage.py test
       python manage.py runserver --noreload


## Account management (added after Stage 3)
- Manage > Users (owner only): add staff, change their role, switch accounts off, set a new password
- Everyone: "Password" button in the top bar to change their own password
- Owner recovery code: shown once at first-run setup (or create one under Manage > Users). It resets a forgotten owner password from the login page ("Forgot the owner password?"). Only a hash is stored. Five wrong tries lock the recovery page for 15 minutes.
- Roles: Owner, Sales staff, Store keeper (table on the Users page). Owners can also open /admin/.
- New migrations: accounts/0002_owner_staff_flags.py and core/0002_recovery_code.py. Keep the 0001 migration files your PC already created.

Update steps: copy files over the project, then
    python manage.py migrate
    python manage.py test
    cd desktop
    npm start          (try it)
    npm run build:server
    npm run dist


## UI polish
- New stylesheet static/css/sis.css (colours, cards, buttons, bigger sales screen)
- Dashboard with quick actions and "Running low" / "Expiring soon" lists
- Sales screen: - / + quantity buttons, bigger total, "Cash received -> change to give" calculator
- App icon (desktop/icon.png, icon.ico). The installer and window use it; the desktop shortcut keeps
  the default Electron icon because the build runs with signAndEditExecutable=false.
- desktop/package.json now lists electron, electron-builder and bootstrap, so copying it over yours is safe.


## UI rework (sidebar, tabs, themes)
- Sidebar sections: Dashboard, Sales, Stock, Reports, Manage. Each section has tabs:
  Sales = New sale | History | Customers; Stock = Products | Stock in | Adjust | History | Categories | Suppliers;
  Reports = Sales | Stock | Credit; Manage = Users | Expenses | Activity | Backup | Settings.
- Tabs and sections are filtered by role. The table is in core/navigation.py (add a page there to give it a tab).
- Theme: Light / Dark / Auto and four accent colours, from the droplet button in the top bar (remembered per computer).
- Motion: soft fade between pages, sliding tab underline. Turned off when Windows "reduce motion" is on.
- Files: templates/base.html, static/css/sis.css, static/js/sis.js, core/navigation.py, core/test_navigation.py


## Create an account with owner approval
- Login page > "Create an account": anyone can fill in the new person's details, but an owner must type their own
  username and password at the bottom to approve it. Owner credentials are only checked once the other details are valid.
- Five wrong owner passwords lock this page for 15 minutes (normal login is not affected).
- Migration: core/0003_register_lockout.py (run python manage.py migrate)


## Type-to-search dropdowns
- Any <select data-searchable> turns into a search box with an alphabetical list (static/js/searchselect.js).
  Every typed word must appear in the option text, in any order and any case; matches are highlighted.
  Keys: Up/Down to move, Enter or Tab to pick, Esc to close, x to clear.
- Used on: Stock in and Adjust stock (product, supplier), Add/Edit product (category), Stock history (product filter), New sale (customer).
- Product options read "Name (barcode) - stock unit in stock". Lists and dropdowns sort case-insensitively.
- No database changes.


## Backgrounds and motion
- Sign-in pages (login, sign-up, recover, setup): abstract accent-coloured artwork that drifts very slowly (inline SVG in base.html, CSS in sis.css)
- App pages: soft accent glow and a faint dot texture at the top of the page; faint accent tint at the bottom of the sidebar
- Theme menu (droplet button) now also has Animations On/Off. Off, or Windows "reduce motion", stops all animation.


## Animations setting (fix)
- Droplet menu > Animations: Auto (follow Windows), On (always animate), Off. Default Auto.
  If Windows "Show animations" is off, Auto keeps animation off and the menu says so; choose On to override.
- Our own sis.css / sis.js / searchselect.js now carry ?v=<file time>, so the app never shows a stale cached copy after an update.
