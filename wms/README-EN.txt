Project Warehouse Management System — ARKAN for Contracting Construction & Mining Work L.T.D
Version 1.0.0-20261216.3

FEATURES
- Top menu: Home, Warehouse, Repairs, Purchasing, Vouchers, Cost centers, Reports, Settings.
- Warehouse: parts, filters and tires inventories, repaired parts, a fixed warehouse-wide search and a section search.
- Repairs: "Repair work completion" in the company form with before/after photos; repairs archive with invoices.
- Vouchers: receipt, issue to a machine, custody/tools handover with returns and employee clearance, and the daily
  issue log (issued to, by and received by), archived by year, month and day.
- Preventive maintenance: in "Service setup" pick a machine, enable its intervals and list filters/oils per interval
  (larger services include smaller ones), then "Record the last earlier service" to set the starting point. Then update
  meters, watch the due board and parts forecast, perform services, and archive S.O.S oil samples with trend charts.
- Cost centers: machine cost center and the full issue log of each machine.
- Security: hashed passwords (at least 8 characters, developer 10), server-side permissions, audit log, 15-minute sign-in
  lock after 5 wrong attempts from the same device, sign-out after 8 idle hours (Settings > Backup), and requests from other
  sites are refused. Backups carry no sign-in sessions and no keys of external services.
- HTTPS (recommended when other devices use the system; otherwise passwords cross the network unencrypted and admins see a warning):
  1) Install mkcert (free) on the server and, in the program folder:  mkcert -install
     then  mkcert -cert-file cert.pem -key-file key.pem <server IP> localhost
  2) In config.ini set  ssl_cert = cert.pem  and  ssl_key = key.pem , then restart (the address becomes https://).
  3) On each phone or other computer, install the mkcert root certificate (rootCA.pem in the folder shown by  mkcert -CAROOT) once.
  The standby remembers the main computer's certificate when it is linked; link it again after renewing the certificate.
  Never forward the system's port to the internet on your router.
- An unsigned development copy accepts unsigned updates only if a file named DEV-ALLOW-UNSIGNED exists in the program folder.
- Settings > Document numbering: format, sequence (yearly, monthly, continuous) and next number for each document.
- Search: a big search box on the dashboard and a full search screen. Click an item to open its section with its row
  highlighted; double-click to open its card.
- Inventory (sections, items, locations) and Physical stock count.
- Cost center: costs by machine, supplier, month, section or category, or two at once, with drill-down.
- Item card with full history; machine card with everything issued to it and its cost.
- Repairs: item, number, machine, sent/return dates, invoice, hour meter and notes.
- Purchase requisitions in the company's own form layout, printed the same way:
  * Numbers like PR260102 (PR + year + month + request number in the month).
  * Picking the machine fills its serial number and hours; each part is checked live (stock, alternatives,
    consumption in both years, date of last order, other open requests).
  * Parts already in stock are not sent to the supplier; they are reserved for the machine, and issuing them to
    another machine before the order arrives shows a warning naming the requisition.
  * When goods arrive: tick what came, enter the invoice; the receipt and the issue to the machine are created.
  * Archive by year and month, with a copy of every printed requisition in Documents\طلبات الشراء.
- Invoices: invoice image (scanner, phone camera or file), receipt voucher, the issue vouchers that used its
  materials, and what is left in stock.
- Eid, the assistant (a forklift), floats on every screen, greets the user at login in writing and by voice,
  reads the reminders, and warns when the internet is down.
- Dashboard reminders: low-stock parts and parts in repair that have not come back.
- Printed signatures for vouchers and requisitions are managed in Settings.
- User types: system admin, project manager, maintenance manager, mechanical engineer, warehouse manager,
  storekeeper and more, with editable permissions.

SETTINGS TO CHECK AFTER INSTALLING
- Scanner: Settings > Scanner for invoice images > Find connected scanners > Test scan > Save.
- Eid's Arabic voice: Windows Settings > Time & language > Speech > Add voices > Arabic.
- Purchase requisition defaults, signatures and archive folder: Settings > Purchase requisition form.

QUICK START (Windows)
1. Install Python 3 (free) from https://www.python.org/downloads/ — tick "Add python.exe to PATH".
2. Unzip this folder to a permanent place, e.g. D:\ArkanWarehouse
3. Double-click START-Windows.bat. Keep the black window open while working; the browser opens automatically.
4. First run: create the developer (owner) account and company details. SAVE the recovery key shown.
5. Create a user for each person under "Users & permissions".

OTHER DEVICES ON THE SAME NETWORK
- Open the address shown in the black window ("Other devices"), e.g. http://192.168.1.20:8080
- On the warehouse computer, run firewall-allow-LAN.bat once (right-click > Run as administrator).
- The server computer is authorized for transactions; other devices are monitoring-only unless authorized
  in Settings > Operations devices.

ORES / WORK SITES (Al-Hasa project)
- Predefined ores: Ore 14 and Ore 46 (edit in Settings > General settings).
- Each issue voucher and work order records the ore; the "Costs by ore" report splits all costs by ore.

BACKUPS
- Data: data\warehouse.db. Automatic backups at every start and every 4 hours (when there are changes)
  in data\backups, with a full Excel copy in data\backups\excel.
- Set an extra backup folder (USB drive / another disk / OneDrive) in Settings > Data protection.
- Restore: Settings > Backups > Restore (developer account). Manual: put warehouse.db from a backup zip
  into the data folder, then start the system.

UPDATING (one click)
1. Put the new version zip as it is, not unzipped (e.g. ArkanWarehouse-v1.0.1.zip), in the system folder
   (it is also found in Downloads).
2. Double-click UPDATE-Windows.bat and press Enter. It stops the system, makes a verified backup (+ Excel copy),
   keeps the current program in _previous, installs the new version and starts it.
3. Developer: Settings > Program files fingerprint > Approve current files.
- Or from inside the system (any device, developer account): Settings > System update > Upload update file, then the
  password. The file is accepted only if signed with the developer's key and newer than the current version; the same
  updater then runs (backup, replace, automatic rollback) and the system comes back by itself within a minute. The result
  shows on that screen, details in data/update-log.txt. Going back to an older version: UPDATE-Windows.bat only.
  Available from 1.0.0-20261210.7 on (updating to .7 itself is done with UPDATE-Windows.bat).
- The data folder and config.ini are never touched; the database upgrades itself on start (adds fields only).
- A failure before the files are replaced leaves the installed version as it is; a failure while replacing
  puts the previous version back automatically.
- Going back: move that version's zip from _previous into the system folder and run UPDATE-Windows.bat.
- What's new in each version: CHANGELOG.txt
MOVING TO A NEW COMPUTER: stop the system and copy the whole folder (with the data folder).
LANGUAGE: switch Arabic / English from the user menu (top corner).
REMOTE ACCESS: Starlink (CGNAT) allows no incoming connections, so use an outgoing secure tunnel from the
  warehouse computer (e.g. Cloudflare Zero Trust, free up to 50 users). Remote devices are monitoring-only.
  Never expose port 8080 to the internet.

Major Components: matrix per machine class (last change by machine meter), full part history, admin part management, import of the Major_Component_Last_Change sheet.
Maintenance and consumption reports: per-machine PM cost, hours, cost/hour, on-time %, oil L/100h, filters; consumption by item.

Ground engaging tools (GET): install tracking by machine meter, supplier and cost; life in hours (and drilled meters for bits); partial teeth replacements; edge flips; auto-suggest from issue vouchers; analysis by part, brand, supplier, model and site.
Tire tracking: fleet tire map by machine type, tread depth readings, wear rate and remaining life, needs by size vs warehouse stock, tread specs per size, import of the TIERS_FOR_ALL_MACHINES sheet.
Workshop tools section; developer label "Developer — System designer".

Real-time standby server: every change (with all attachments) replicated within 1-2 seconds, periodic data fingerprint check, read-only standby, promote on failure.
Windows setup wizard (Inno Setup): main/standby role, data folder off the Windows disk (warning), start-up service, firewall, locked folder permissions, no sleep.
Signed releases: deleted/modified program files restored automatically; unsigned updates refused. Warning when data is on the Windows disk.

Phone app (PWA) and weak connectivity: the app shell (~250 KB gzipped) is cached on the phone and updates itself with each build; no balances or costs are ever stored on the phone. When the server is unreachable a red "Not connected" bar appears and retries every 10 seconds; nothing is saved while offline. Installing as an app needs https: Tailscale off-site, or on-site use mkcert (mkcert -install; mkcert -cert-file cert.pem -key-file key.pem <main IP> <standby IP> localhost), set ssl_cert/ssl_key in config.ini, and install only rootCA.pem on phones as a CA certificate (never copy rootCA-key.pem). Then Chrome menu → Install app, or Safari Share → Add to Home Screen.

Standalone training copy: the Windows setup wizard installs it next to the system (option on by default): a separate program folder named like the system folder + "-Training", with its own database, settings and service (config.ini: mode = training, port = system port + 1, usually 8081), and an "ARKAN Training System" desktop shortcut. It never touches the real system. Without the setup wizard (zip), run make-training-copy.bat once, then START-Windows.bat inside the new folder. The first-time setup loads the demo data and three training accounts. Trainees open http://<computer IP>:8081 and click their role card (storekeeper, mechanical engineer, maintenance manager) with no password, and their guided tour starts. A yellow bar marks every page. The administrator sees "Reset data" (restores the demo data and signs everyone out). The training copy sends no phone alerts, never works with a standby computer and never copies to the extra backup folder or archive. When you update the system (Settings > System update), keep "Also update the training copy with the same file" ticked: the training copy is updated right after the system. UPDATE-Windows.bat asks the same question.
