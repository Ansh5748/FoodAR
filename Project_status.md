# DishLook AR Menu - Project Status 
 
 ## 1. Project Overview 
 An AR-powered menu system for restaurants that allows customers to scan QR codes and view 3D models, 360° videos, or 2D images of food items before ordering. 
 - **Backend**: FastAPI (Python) 
 - **Frontend**: React (JavaScript, Tailwind CSS, Shadcn UI) 
 - **Database**: MongoDB (using Motor for async operations) 
 - **AR Engine**: A-Frame (Web-based AR for 3D/360° rendering) 
 - **3D Venue & Operations Engine (v2)**: Three.js / React Three Fiber (`@react-three/fiber`, `@react-three/drei`), WebSockets, procedural PBR-lite prop recipes, WebAudio + browser TTS (100% free/open-source, INR/GST-ready)
 
 ## 2. Implementation Status 
 
 ### ✅ Backend (Completed) 
 - [x] **Authentication**: JWT (Access/Refresh), Role-based (Super Admin, Admin, Restaurant Owner). 
 - [x] **Restaurant Management**: Registration, Profile management, and Setup workflow. 
 - [x] **Menu Management**: CRUD operations for food items with category support (Starters, Main Course, Desserts, Drinks). 
 - [x] **Food Library**: Pre-built library of 3D models and assets for quick item creation. 
 - [x] **Master QR Generation**: Unified QR code generation for the entire restaurant menu. 
 - [x] **QR Generation**: Automated QR code generation for every food item. 
 - [x] **Analytics**: Tracking QR scans and AR views with support for event-based logging. 
 - [x] **Feedback System**: Customer feedback with ratings, types, and image uploads. 
 - [x] **Email Service**: SMTP (Gmail) for forgot password and notifications. 
 - [x] **File Storage**: Local filesystem-based storage for user-uploaded images and 3D models. 
 - [x] **v2 Dynamic Booking & Availability Engine (`services/availability_service.py`, `services/booking_service.py`, `routers/bookings.py`)**: Real MongoDB availability calculated from `tables`, active `bookings`, and unexpired `holds` using overlapping time-window checks (eliminating false "Full" states). Supports configurable operating hours (`opening_time` default `10:00`, `closing_time` default `22:00`), `avg_booking_duration_mins` (`60`), and `slot_step_mins` (`30`/`60`/`90`), combinable table pairing, automatic `db.tables` sync from active 3D scenes, atomic 4-minute holds with sparse unique `reservation_key` double-booking guard, guest modify/cancel via signed tokens, and live waitlist APIs.
 - [x] **v2 Multi-Floor Parametric 3D Scene Generator (`services/scene_templates.py`, `services/scene_service.py`, `routers/scenes.py`)**: 59 deterministic parametric venue templates (`dishlook.scene.v2`) spanning 7 non-square architectural footprints (`l_shape`, `u_shape_courtyard`, `curved_atrium`, `terraced_rooftop`, `container_stack`, `narrow_bistro`, `hex_island`), true stacked 1/2/3-floor generation (`floor_level` `0`/`1`/`2` at `4.0m` height) with mezzanine/terrace cutouts, glass balustrades, structural columns, glowing fascia trim, working staircases (`0→1`, `1→2`), animated glass elevator shafts on 3-floor venues, and guaranteed interior left-side sculpted Reception Desk placement.
 - [x] **v2 Procedural 3D Object Catalog (`core/props.py`)**: 241 multi-part procedural props across 14 categories (`seating`, `sofa`, `tables`, `canopy`, `architecture`, `structure`, `bar`, `lighting`, `nature`, `decor`, `wayfinding`, `tech`, `tableware`, `npc`), including luxury Indian metro / Dubai skyline hero props (glowing perforated planters, laser-cut jaali screens, sculpted fluted marble reception desk, illuminated curved onyx bar, champagne tower, curved bouclé/velvet sectionals, reflecting infinity pool, bioclimatic louver pergola, curved glass curtain wall, floating glass staircase, glass elevator, neon quote sign, brass pendant cluster, ribbed swivel barstool, VIP throne, and animated named NPCs). Supports `include_parts=true` on `GET /api/v2/scene/props`.
 - [x] **v2 2-Slot Scene Manager (`models/scene.py`, `routers/scenes.py`)**: Per-restaurant `slot_1` / `slot_2` persistence with canonical slot normalization (prevents `invalid slot` errors), static `/scenes/preview` route, active guest slot switching, rename, duplicate, reset-to-template, delete with auto-promotion, and `PUT /api/v2/restaurants/{id}/scenes/{slot}/graph` for saving custom prop/layout edits.
 - [x] **v2 3D Operational Floors & Tables (`routers/floors.py`, `routers/tables.py`, `models/floor.py`, `models/table.py`)**: Floor CRUD, layout save with table sync, table merge/split, maintenance blocking, printable QR sheet export, and 30-day table booking heatmap data.
 - [x] **v2 Table Sessions, Orders, KDS & Billing (`routers/orders.py`, `routers/bills.py`, `services/table_session_service.py`, `services/order_service.py`, `services/billing_service.py`)**: Table-scoped QR sessions, dine-in & add-on ordering, kitchen display workflow, and INR/GST billing calculations.
 - [x] **v2 Service Calls & Escalation (`routers/service_calls.py`, `services/service_call_service.py`, `services/escalation_service.py`)**: Waiter call & bill request endpoints with 60s cooldown, acknowledgement, and automatic unacked escalation to manager/counter.
 - [x] **v2 Staff RBAC & Employees (`routers/employees.py`, `services/employee_service.py`, `core/permissions.py`)**: Scoped restaurant-employee accounts, invite-token acceptance flow, role-based operational permissions (`edit_3d_floor`, `manage_bookings`, `view_orders`, `process_bills`, `accept_waiter_calls`, `view_analytics`).
 - [x] **v2 Hospitality, CRM, Stock & Reports (`routers/hospitality.py`, `routers/menu_stock.py`, `routers/reports.py`, `services/hospitality_service.py`, `services/menu_service.py`, `services/report_service.py`)**: Arrival confirmation, late-booking flagging, table cleaning timer, waitlist pager, guest CRM/loyalty + thank-you emails, shift handover notes, live stock/86 board, low-stock alerts, analytics summary, and Z-reports (JSON/CSV).
 - [x] **v2 Realtime WebSockets & Indexes (`routers/ws.py`, `core/ws_manager.py`, `core/indexes.py`, `core/audit.py`, `core/rate_limit.py`)**: Scoped WebSocket channels (`floor`, `bookings`, `waitlist`, `scene`), MongoDB index registry (`create_v2_indexes`), audit logging, and guest API rate limiting.
 
 ### ✅ Frontend (Completed) 
 - [x] **Auth Pages**: Login, Register, Forgot/Reset Password. 
 - [x] **Dashboards**: Multi-role support for Super Admin (Admin management), Admin (Restaurant oversight), and Restaurant Owner (Menu/Analytics/Master QR). 
 - [x] **Menu Management UI**: Dialog-based CRUD for food items with asset preview selection. 
 - [x] **Unified Menu Page**: A premium, book-style digital menu with a "Welcome" cover page, animated page-turning, and single-line item layouts (Name, Price, AR Preview). 
 - [x] **Custom Collections**: Support for dynamic, restaurant-defined categories with an intuitive category filter. 
 - [x] **AR Viewer Interface**: Optimized AR experience with A-Frame, including orange theme loading screen, asset preloading, and responsive standard scaling (80% mobile, 40% desktop). 
 - [x] **Food Library UI**: Browsable library of high-quality food assets. 
 - [x] **Feedback UI**: Professional customer feedback form for restaurant guests. 
 - [x] **Design System**: Modern UI with Tailwind CSS, Shadcn components, and custom gradients (`brand`, `ar`, `success`, `food`). 
 - [x] **v2 Full-Screen Interactive Guest 3D World (`components/scene3d/GuestWalkthrough.jsx`)**: True `100vw × 100vh` viewport canvas at `/venue/:restaurantId` with translucent glass HUD overlays directly over the live 3D scene. Includes outside plaza spawn, smooth walk-in sequence with entrance confetti/sparkler burst, left-side Reception Desk dialogue (`Maya · Reception`), live dynamic time-slot picker (`10:00`–`22:00`), 3D click-to-preview table selection with camera glide, occasion/accessibility/allergy options, demo advance-payment bypass toggle, walk-to-seat confirmation (`"We will have your order ready on time—waiting for you."`), at-venue action dock (**Confirm Arrived**, **Call Waiter** with 60s cooldown & reason chips, **Order / Add-On**, **Request Bill**, **Share Table**), click-to-move / WASD / mobile D-pad controls, floor cutaway switcher (`All`, `G`, `F1`, `F2`), working camera reset (`Compass`), live lighting override dropdown, WebAudio lounge music + free browser TTS Reception voice guide, and floating circular orange **Feedback button** (replacing the "Made by Divyansh" badge on `/venue/` routes via `BrandingBadge.jsx`).
 - [x] **v2 Swipeable Menu Card Overlay (`components/scene3d/MenuCardOverlay.jsx`)**: Reusable cream-and-serif book menu card overlay (no hero header/footer) used for both **Pre-order** (at Reception) and **Order / Add-On** (at the table), featuring category pills, swipeable pages (`embla-carousel-react`), card-footer **Prev / Next** controls, keyboard Arrow/Escape shortcuts, AR Preview links, inline `+`/`−` cart controls, and bottom **Send Order / Done** bar.
 - [x] **v2 Upgraded 3D Scene Renderer (`components/scene3d/SceneRenderer.jsx`, `PropMesh.jsx`, `sceneUtils.js`, `assetLoader.js`)**: Procedural gradient twilight/golden-hour sky dome, urban metro skyline silhouettes, beveled non-square floor slabs with mezzanine cutouts, illuminated plaza walkway, animated glass elevator cab, instanced entrance confetti burst, live lighting override with re-baked PMREM `<Environment key={lightingKey}>`, damped smooth camera glides, `InstancedMesh` rendering, `AdaptiveDpr` (`dpr={[1, 1.5]}`), optional Meshopt/DRACO/KTX2 hookups, floating NPC name tags, and automatic 2D canvas fallback on WebGL context loss.
 - [x] **v2 3D Floor Builder & Venue Studio (`components/floor3d/FloorBuilder.jsx`, `FloorCanvas.jsx`, `SceneObjects.jsx`, `Floor2DMap.jsx`, `components/scene3d/VenueStudio.jsx`, `SceneStudio.jsx`)**: Defaults to **Venue Studio** with the docked 2-slot manager (`slot_1` / `slot_2`), 59 multi-floor non-square templates, floor cutaway switcher, 241-object searchable catalog, snap-to-grid placement, undo/redo, Save Edits persistence, and Guest View preview. **Layout mode** now includes the full **241+ Venue Studio object catalog** (`All (241)` tab with search & category filters) alongside the original `Basic (11)` quick-draft objects, renders full multi-part `<PropMesh>` recipes in `FloorCanvas`, provides a Create Ground Floor empty-state CTA, supports 2D map drag-and-drop (fixed `onEndDrag` bug), table merge/split, QR sheet printing, and 30-day heatmap overlay.
 - [x] **v2 Booking & Policy Management UI (`components/booking/BookingFlow.jsx`, `BookingManage.jsx`, `BookingsManager.jsx`, `dashboard/Dashboard.jsx`)**: Classic booking flow with real slot `status_label` (`available` / `limited` / `past` / `Full`), signed manage/modify/cancel link page, staff Bookings Manager with waitlist seating & Policy tab (`opening_time`, `closing_time`, `avg_booking_duration_mins`, `slot_step_mins`), and inline operating-hours editing inside Dashboard's Edit Restaurant Profile form.
 - [x] **v2 Staff Operations Pages**: `KDSBoard.jsx` (`/restaurant/:id/kds`), `CounterPOS.jsx` (`/restaurant/:id/pos`), `EmployeesManager.jsx` (`/restaurant/:id/employees`), `ServiceAlerts.jsx` (`/restaurant/:id/service-alerts`), `GuestsCRM.jsx` (`/restaurant/:id/guests`), `TableOrder.jsx` (`/table/:tableId`), `StaffLogin.jsx` (`/staff/login`), and `StaffAcceptInvite.jsx` (`/staff/accept`).
 
 ### ✅ Tested 
 - [x] **Backend Tests**: Root API, Auth flow, Restaurant/Food creation via `backend_test.py`. 
 - [x] **Manual Verification**: Role-based access control, AR model rendering, and QR code redirection. 
 - [x] **v2 Automated Backend Verification**: `py_compile` syntax checks across v2 backend modules & `backend_test.py`; verified **241 multi-part procedural props** across 14 groups; verified **59 templates × 3 floors = 177 scene graphs** (0 missing prop IDs, 7 non-square footprints, staircases on 2F/3F, glass elevator on 3F, left-side reception desk across all templates).
 - [x] **v2 Live MongoDB Dynamic Availability Tests**: Confirmed empty future dates show all eligible tables free across hourly `10:00`–`21:00` slots; confirmed overlapping bookings mark only conflicting windows `Full` for both `60m` and `30m` slot steps.
 - [x] **v2 Frontend Production Builds (`npm run build`)**: Verified clean compiled production bundles after upgrading Guest 3D World, lighting/camera/voice controls, swipeable MenuCardOverlay, 241+ object Layout palette, and Venue feedback button.
 - [x] **v2 Test Suite Additions (`backend_test.py`)**: Added `test_dynamic_booking_slots_v2` and `test_multifloor_footprints_reception_v2` alongside existing v1/v2 regression tests.
 
 ### ✅ Architecture Decisions 
 - [x] **Granular RBAC**: Permission-based access for admins (e.g., `view_sales_data`, `edit_food_library`). 
 - [x] **Hybrid AR**: Support for 3D (GLB), 360° Video, and 2D Images to cater to different restaurant needs. 
 - [x] **Scalable DB**: MongoDB for flexible food item attributes and analytics storage. 
 - [x] **v2 100% Free / Open-Source Stack**: Zero paid SaaS APIs — procedural JSON prop recipes (`core/props.py`), WebAudio synthesis + browser `speechSynthesis`, Gmail SMTP, local MongoDB, INR/GST defaults.
 - [x] **v2 Scene-to-Table Single Source of Truth**: Automatic `sync_scene_tables()` keeps `db.tables` aligned with active 3D scenes so booking slots never drift or falsely report `Full`.
 - [x] **v2 Instanced PBR-Lite Rendering**: Shared `<InstancedPropGroup>` draw calls, baked `ContactShadows` (`frames={1}`), procedural PMREM `<Environment>`, capped `dpr={[1, 1.5]}`, `AdaptiveDpr`, and automatic 2D WebGL-loss fallback for smooth browser performance.
 - [x] **v2 Atomic Double-Booking Guard**: Sparse unique `reservation_key` index plus overlapping interval queries prevent race conditions across concurrent holds and bookings.
 
 ### 🚧 Pending 
 - [ ] **Multi-item Menu View**: Currently, users scan per-item QRs. Need a unified menu view for easier browsing. 
 - [ ] **Advanced Animations**: Currently limited default rotation/scale. Need complex item-specific animations. 
 - [ ] **Layout ↔ Venue Studio 1-Click Sync**: Auto-mirror props/tables between operational `db.floors` (Layout) and `db.scenes` (Venue Studio).
 - [ ] **Direct Drag/Rotate of Individual Props in Venue Studio**: Add click-to-select, gizmo drag, and Q/E rotate for placed props inside `VenueStudio.jsx` (matching Layout mode).
 - [ ] **Live WebSocket Table Status Subscription in Guest 3D World**: Subscribe `GuestWalkthrough.jsx` to `/ws` `table.status` / `booking.confirmed` events so multiple concurrent guests see tables turn red in real time without refresh.
 - [ ] **Atmosphere Particle Layers**: Add lightweight instanced rain streaks for `rainy_cozy` and golden dust/fireflies for `golden_hour` / `warm_evening`.
 
 ### ❌ Issues 
 - [ ] **Model Loading Speed**: Large 3D models can take time to load on slower mobile networks. 
 - [ ] **QR Management**: Handling 100s of QRs for a large menu is currently cumbersome for owners. 
 - [ ] **Frontend Bundle Size**: Production `main.js` is ~529 kB gzipped due to eager loading of `three` / `@react-three/fiber` / `drei` (needs `React.lazy()` route code splitting).
 - [ ] **Legacy Saved Scenes**: Existing restaurants with pre-v2 saved scenes need a 1-click regenerate/save in **3D Floor Builder → Venue Studio** to upgrade to multi-floor slabs, staircases, elevator, and luxury props.
 
 ## 3. Next Plan 
 1.  **E-commerce Style Menu**: Build a unified restaurant menu page where users can browse all items after scanning one QR code, similar to an e-commerce platform. 
 2.  **Interactive 3D Animations**: Implement 100+ animations for 3D models (cooking, floating, revolving, etc.) that trigger on interaction or as idle states. 
 3.  **Automated QR Menu Card**: Generate a single professional PDF/Digital menu card where each item has its price and name with an embedded AR scan option. 
 4.  **Optimization**: Improve asset compression for faster AR loading on mobile devices. 
 5.  **Route Code Splitting (v2)**: Wrap heavy 3D/AR routes (`GuestWalkthrough`, `FloorBuilder`, `SceneStudio`, `ARViewer`) in `React.lazy()` + `<Suspense>`.
 6.  **Unified Venue & Layout Editing (v2)**: Add 1-click sync between `VenueStudio` and `FloorBuilder` Layout plus in-canvas drag/rotate for individual placed props in `VenueStudio`.
 7.  **Realtime Multi-Guest Floor Presence (v2)**: Hook `GuestWalkthrough` to WebSocket table updates and add weather/ambience particles (`rainy_cozy` rain, `golden_hour` glow).
 8.  **Richer Menu Card Visuals (v2)**: Add veg/non-veg indicators, spice badges, and fallback dish photography inside `MenuCardOverlay.jsx` and `RestaurantMenu.jsx`.
 
 ## 4. DishLook v2 Route & Module Quick Reference
 
 ### Frontend Routes (`APP/frontend/src/App.js`)
 | Route | Component | Access |
 | --- | --- | --- |
 | `/venue/:restaurantId` | `GuestWalkthrough` (Full-Screen 3D World + Booking + Swipeable Menu + Feedback FAB) | Public |
 | `/book/:restaurantId` | `BookingFlow` (Classic booking flow) | Public |
 | `/booking/manage` | `BookingManage` (Signed modify/cancel link) | Public |
 | `/table/:tableId` | `TableOrder` (Table QR dine-in ordering & waiter call) | Public |
 | `/menu/:restaurantId` | `RestaurantMenu` (Book-style digital menu + AR links + Feedback FAB) | Public |
 | `/ar/:foodItemId` | `ARViewer` (A-Frame AR viewer) | Public |
 | `/restaurant/:restaurantId/floor` | `FloorBuilder` (Venue Studio default + Layout with 241+ objects) | Owner |
 | `/restaurant/:restaurantId/scene-studio` | `SceneStudio` (Standalone 2-slot Scene Studio) | Owner |
 | `/restaurant/:restaurantId/bookings` | `BookingsManager` (Bookings, Waitlist & Policy settings) | Owner |
 | `/restaurant/:restaurantId/kds` | `KDSBoard` (Kitchen Display System) | Staff / Owner |
 | `/restaurant/:restaurantId/pos` | `CounterPOS` (Counter POS & INR/GST billing) | Staff / Owner |
 | `/restaurant/:restaurantId/employees` | `EmployeesManager` (Staff accounts & RBAC) | Staff / Owner |
 | `/restaurant/:restaurantId/service-alerts` | `ServiceAlerts` (Waiter/Bill call queue & escalation) | Staff / Owner |
 | `/restaurant/:restaurantId/guests` | `GuestsCRM` (Guest CRM & loyalty) | Staff / Owner |
 | `/staff/login`, `/staff/accept` | `StaffLogin`, `StaffAcceptInvite` | Public |
 
 ### Backend v2 Routers (`APP/backend/routers/`)
 `bookings.py`, `scenes.py`, `floors.py`, `tables.py`, `orders.py`, `bills.py`, `service_calls.py`, `employees.py`, `hospitality.py`, `menu_stock.py`, `reports.py`, `ws.py`
 
 ### Backend v2 Services (`APP/backend/services/`)
 `availability_service.py`, `booking_service.py`, `scene_templates.py`, `scene_service.py`, `table_session_service.py`, `order_service.py`, `billing_service.py`, `service_call_service.py`, `escalation_service.py`, `employee_service.py`, `hospitality_service.py`, `menu_service.py`, `qr_service.py`, `report_service.py`, `email_service.py`

