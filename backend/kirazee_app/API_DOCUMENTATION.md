# Kirazee Core App API Documentation

- Base path: `/kirazee/`
- Purpose: Core account and navigation services: registration, OTP login, profile and addresses, mode switching, comprehensive user snapshot, and contextual navigation.

## Database Tables Used
- Core: `registrations`, `otps`, `user_address`
- Business meta: `businesses`, `business_mapping`, `business_owner_details`, `business_financials`, `business_types`, `business_features`
- Navigation: `NavigationItem`

## Endpoints (kirazee_app/urls.py)

### App Sitemap
- GET `/` → `sitemap`
  - Returns HTML page `flowchat.html`.

### Registration & OTP
- POST `/register/` → `RegistrationAPIView`
  - Body (JSON): `{ firstName, lastName, countryCode, mobileNumber, emailID, dob?, tokenID?, uuid?, os? }`
  - Behavior: Validates via `RegistrationSerializer`. Creates `otps` row and sends OTP via email/WhatsApp.
  - 201: `{ status: 'success', otp_sent_status: 1, message, data: { user_id, emailID, user_mode } }`
  - 400: Validation errors with details (e.g., conflicts, unverified account scenarios).

- POST `/verify-otp/` → `OtpVerificationAPIView`
  - Body: `{ mobile, otp }`
  - Dev shortcut: OTP `310725` accepted.
  - 200: `{ verification_status: true, message, user_details: {...} }`
  - 400/404: missing/expired/invalid OTP, user not found.

- POST `/login/` → `LoginAPIView`
  - Body: `{ mobile | emailID, tokenID?, uuid? }`
  - Behavior: Generates OTP (updates existing unused OTP or creates new). Sends via email/WhatsApp.
  - 200: `{ message, otp_sent_status: true, mobile, emailID, is_verified, is_active, user_mode }`
  - 404: user not registered. 403: user not verified.

- POST `/verify-login-otp/` → `VerifyLoginOtpAPIView`
  - Body: `{ mobile | emailID, otp }`
  - Dev shortcut: OTP `310725` accepted.
  - 200: `{ verification_status: true, message, user_details: {...} }`
  - 400/404: invalid or used OTP, user not found.

- GET `/logout/` → `LogoutAPIView`
  - Query: `?userID=<user_id>`
  - Sets `is_active = false` if currently active.
  - 200: `{ message, is_active }` or message that user already logged out.

### User Mode & Profile
- POST `/change_mode` → `ChangeModeAPIView`
  - Query: `?userID=<user_id>`
  - Body: `{ mode_to: 'consumer' | 'retail business' | 'delivery partner' }` (normalized to `consumer`, `retail_business`, `delivery_partner`).
  - 200: `{ message, current_mode, user_details }` or already-in-mode message.
  - 400/404 for bad input or missing user.

- POST `/update-profile` → `UpdateProfileAPIView`
  - Query: `?userID=<user_id>`
  - Body (form-data): `firstName?`, `lastName?`, `dob?`, `profileurl?` (image file). Forbids `mobileNumber` and `emailID` updates.
  - Image handling: compresses/saves under `media/profiles/` and returns absolute URL.
  - 200: `{ message: 'profile update successfully'|'no changes', details: {...} }`.

- DELETE `/update-profile` → `UpdateProfileAPIView`
  - Query: `?userID=<user_id>`
  - Rules: if `is_active == 0` → 403 block; if `is_verified == 0` → hard delete; else soft delete (`status=0`, `is_active=0`).
  - 200: `{ message, user_details? }` or 403/404.

 - PATCH `/update-profile-image` → `UpdateProfileImageAPIView`
   - Query: `?userID=<user_id>`
   - Body (form-data): `profile_image` (image file). Also accepts `profileurl` for backward compatibility.
   - Behavior: compresses/saves under `media/profiles/` and returns absolute URL.
   - 200: `{ "message": "Profile updated successfully", "profile_image": "https://<host>/kirazee/media/profiles/KIR<user_id><timestamp>.jpg" }`

### Profile & Addresses
- GET `/user-profile/` → `UserProfileAPIView`
  - Query: `?userID=<user_id>`
  - 200: `{ user_details, business_owner_details? }` (when `user_mode = 'retail_business'`) using `business_mapping` and `business_owner_details`.

- GET `/user-addresses/` → `UserAddressesAPIView`
  - Query: `?userID=<user_id>`
  - 200: `{ user_address: [ { id, address_type, tag, is_default, address, ... } ] }`

- POST `/address` → `AddressAPIView`
  - Query: `?userID=<user_id>`
  - Body: `{ address_type: 'home'|'work'|'other', tag? (required if other), is_default?, address: { Door no, street, city/town, state, pincode, country, latitude?, longitude? } }`
  - Upsert singleton for `home`/`work`; creates new for `other`. Handles default switching.
  - 200: `{ message, user_address: [...] }`.

- PATCH `/address` → `AddressAPIView`
  - Query: `?userID=<user_id>&id=<address_id>`
  - Body: any of `address_type`, `tag`, `is_default`, `address`.
  - 200: `{ message, user_address: [...] }`.

- DELETE `/address` → `AddressAPIView`
  - Query: `?userID=<user_id>&id=<address_id>`
  - Soft-deletes the address and clears default.
  - 200: `{ message, user_address: [...] }`.

### Comprehensive User Snapshot
- POST `/user-comprehensive` → `UserComprehensiveDetailsAPIView`
  - Query: `?userID=<user_id>&whichapp=kirazee` (whichapp optional)
  - Returns:
    - `user_details` from `registrations` (with absolute `profileUrl`).
    - `user_address` from `user_address` (active only).
    - For `retail_business`/`retail_business_owner`:
      - `user_business` from `businesses`, with absolute `logo`/`banner`, expanded `business_features` from `business_features`, `businessTypeDetails` from `business_types`, and `sub_level` children/parent business if applicable.
      - `business_financial_details` from `business_financials`.
  - Notes: uses raw SQL across the above tables.

### Navigation
- GET `/navigation` → `NavigationAPIView`
  - Query: `?mode=<consumer|retail_business|retail_business_owner|delivery_partner>&category=<restaurants|groceries|...>&business_id=<id>&type=<R02?>`
  - Returns `{ navigation: [NavigationItem...] }` where items depend on mode/category/business context.
  - Internals: fetches specific IDs via `_get_*_navigation()` and serializes visible rows from `NavigationItem`.

## Cross-App References
- None required for this app; it is the source of core user, business meta, and navigation data used by other apps.

## Notes
- OTP Dev code `310725` is accepted for both registration and login flows.
- Image URLs are built with request base: see `build_profile_url()`, `build_business_logo_url()`, `build_business_banner_url()` in `kirazee_app/views.py`.
