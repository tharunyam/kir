# Delivery App API Documentation

- Base path: `/kirazee/delivery-partner/`
- Purpose: Delivery partner profile/location, order assignment/management, OTP verification, and listings for partners.
- Key tables: `delivery_partner`, `deliverylocationhistory`, `delivery_orderotp`; cross-app `orders`, `Groceries_orders`, `Grocery_deliver_details`, `businesses`, `registrations`.

## Endpoints (delivery/urls.py)

### Profile & Registration
- GET `/get-profile/` → `GetDeliveryPartnerProfileView`
- POST `/register/` → `RegisterDeliveryPartnerView`
  - Purpose: Manage partner profile. DB: `delivery_partner`.

- GET `/boys/` → `DeliveryPartnerListView`
  - Purpose: List partners (admin/owner).

### Location
- POST `/update-location/` → `UpdateDeliveryPartnerLocation`
  - Body: `{ delivery_partner_id, order_id, latitude, longitude }`
  - Effect: Updates partner location; emits WS status update. DB: `delivery_partner`; may log to `deliverylocationhistory` in other flows.

### Business Owner Services
- GET `/display/active-partners/` → `ActiveDeliveryPartnersView`
  - Purpose: List currently active/available partners for assignment.

- POST `/assign-order/` → `AssignOrderView`
  - Purpose: Assign order to partner.
  - DB: ties into standard `orders` or grocery `Grocery_deliver_details` for grocery.

### Orders (Partner)
- GET `/orders/nearby/` → `NearbyOrdersView`
- GET `/display-took-orders/` → `DeliveryPartnerOrdersView`
- GET `/assigned-orders/` → `AssignedOrdersView`
- POST `/orders/<int:order_id>/accept/` → `OrderAcceptView`
- POST `/orders/<int:order_id>/status/` → `OrderStatusUpdateView`
- GET `/orders/<int:order_id>/` → `OrderDetailsView`
  - Purpose: Nearby, accepted, assigned lists; status updates and details.
  - DB: `orders` and `Groceries_orders` (+ joins to `businesses`, `registrations`).

### OTP
- POST `/send-order-otp/` → `SendOrderOTPView`
- POST `/verify-order-otp/` → `VerifyOrderOTPView`
- POST `/resend-order-otp/` → `ResendOrderOTPView`
  - Purpose: OTP lifecycle for delivery handoff. DB: `delivery_orderotp`.

### History & Misc
- GET `/delivery-order-history/` → `DeliveryOrderHistoryView`
- GET `/pending-orders/` → `PendingOrdersView`
- GET `/debug/grocery-orders/` → `GroceryOrdersDebugView`

## Common Responses
- Success: `{ message | data }`
- Errors: 400/403/404/500 with `{ error | message }`

## Notes
- Location updates broadcast to a Channels group `order_<order_id>`.
- Mixed standard and grocery order systems are unified via raw SQL in services.
