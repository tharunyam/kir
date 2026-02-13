# Kirazee Admin Dashboard API Services

This document provides comprehensive documentation for the Kirazee Admin Dashboard API services that allow administrators to manage businesses, orders, and delivery providers across the entire platform.

## 🏗️ Architecture Overview

The admin services are built using Django REST Framework and provide four main service categories:

1. **Business Management Service** - Manage all businesses on the platform
2. **Order Management Service** - Manage all orders across all businesses  
3. **Analytics & Reporting Service** - Comprehensive business intelligence and Power BI integration
4. **Delivery Provider Management Service** - Manage delivery partners and assignments

## 🔐 Authentication & Authorization

All admin endpoints require admin-level authentication. Implement appropriate middleware to verify admin privileges before accessing these endpoints.

---

## 📊 1. Business Management Service

### 1.1 List All Businesses (Comprehensive)

**Endpoint:** `GET /api/v1/admin/businesses`

**Description:** Retrieve comprehensive business details from all related tables including owner information, financial details, and analytics.

### 1.2 List All Businesses (Simple)

**Endpoint:** `GET /api/v1/admin/businesses-simple`

**Description:** Retrieve a paginated list of all businesses with filtering capabilities.

**Query Parameters:**
- `page` (int, optional): Page number (default: 1)
- `limit` (int, optional): Items per page (default: 20, max: 100)
- `status` (string, optional): Filter by status (`active` or `inactive`)
- `business_type` (string, optional): Filter by business type code
- `search` (string, optional): Search by business name

**Response Example:**
```json
{
  "success": true,
  "message": "Business data retrieved successfully",
  "pagination": {
    "total_businesses": 150,
    "current_page": 1,
    "per_page": 20,
    "total_pages": 8,
    "has_next_page": true,
    "has_prev_page": false
  },
  "businesses": [
    {
      "business_id": "KIR123456789",
      "businessName": "Spicy Bites Restaurant",
      "businessType": "R02",
      "business_type_name": "Restaurant",
      "status": "Active",
      "payment_status": "Paid",
      "created_at": "2025-09-25T10:00:00Z",
      "address": "123 Main Street, City",
      "businessNumber": "+1234567890",
      "businessEmail": "contact@spicybites.com",
      "total_orders": 245,
      "total_revenue": 15750.50
    }
  ]
}
```

### 1.2 Update Business Status

**Endpoint:** `PATCH /api/v1/admin/businesses/{business_id}/status`

**Description:** Update the operational status of a specific business.

**Request Body:**
```json
{
  "new_status": "Inactive"
}
```

**Valid Status Values:** `Active`, `Inactive`

**Response Example:**
```json
{
  "success": true,
  "message": "Business status updated successfully",
  "business_id": "KIR123456789",
  "business_name": "Spicy Bites Restaurant",
  "current_status": "Inactive"
}
```

### 1.3 Update Business Payment Status

**Endpoint:** `PATCH /api/v1/admin/businesses/{business_id}/payment-status`

**Description:** Update the payment status of a specific business.

**Request Body:**
```json
{
  "new_payment_status": "Paid"
}
```

**Valid Payment Status Values:** `Paid`, `Pending`

**Response Example:**
```json
{
  "success": true,
  "message": "Payment status updated successfully",
  "business_id": "KIR123456789",
  "business_name": "Spicy Bites Restaurant",
  "current_payment_status": "Paid"
}
```

### 1.4 Deactivate Business

**Endpoint:** `DELETE /api/v1/admin/businesses/{business_id}`

**Description:** Soft-delete (deactivate) a business. This sets the status to inactive rather than permanently deleting the record.

**Response Example:**
```json
{
  "success": true,
  "message": "Business deactivated successfully",
  "business_id": "KIR123456789",
  "business_name": "Spicy Bites Restaurant"
}
```

---

## 📦 2. Order Management Service

### 2.1 List All Orders

**Endpoint:** `GET /api/v1/admin/orders`

**Description:** Retrieve all orders across the platform from both standard and grocery order systems.

**Query Parameters:**
- `page` (int, optional): Page number (default: 1)
- `limit` (int, optional): Items per page (default: 20, max: 100)
- `status` (string, optional): Filter by order status
- `order_type` (string, optional): Filter by order type (`delivery`, `pickup`)
- `business_id` (string, optional): Filter by specific business

**Response Example:**
```json
{
  "success": true,
  "message": "Orders retrieved successfully",
  "pagination": {
    "total_orders": 1250,
    "current_page": 1,
    "per_page": 20,
    "total_pages": 63,
    "has_next_page": true,
    "has_prev_page": false
  },
  "orders": [
    {
      "order_system": "standard",
      "order_id": 1001,
      "order_number": "ORD-1001-2025",
      "status": "confirmed",
      "order_type": "delivery",
      "total_amount": 350.50,
      "created_at": "2025-09-26T14:30:00Z",
      "business_id": "KIR123456789",
      "business_name": "Spicy Bites Restaurant",
      "customer_name": "John Doe",
      "customer_phone": "+1234567890",
      "delivery_partner_name": "Mike Wilson"
    },
    {
      "order_system": "grocery",
      "order_id": 2001,
      "order_number": "GRO-2001",
      "status": "packed",
      "order_type": "delivery",
      "total_amount": 125.75,
      "created_at": "2025-09-26T15:15:00Z",
      "business_id": "KIR987654321",
      "business_name": "Fresh Mart Grocery",
      "customer_name": "Jane Smith",
      "customer_phone": "+0987654321",
      "delivery_partner_name": null
    }
  ]
}
```

### 2.2 Update Order Status

**Endpoint:** `PATCH /api/v1/admin/orders/{order_id}/status`

**Description:** Update the status of any order with admin privileges. Allows status transitions that may not be available to regular users.

**Request Body:**
```json
{
  "new_status": "out_for_delivery",
  "order_system": "standard"
}
```

**Valid Status Values:** 
- `pending`, `confirmed`, `preparing`, `ready`, `assigned`
- `picked_up`, `travelling`, `out_for_delivery`, `delivered`
- `completed`, `cancelled`

**Order System Values:** `standard`, `grocery`

**Response Example:**
```json
{
  "success": true,
  "message": "Order status updated successfully",
  "order_id": 1001,
  "order_system": "standard",
  "previous_status": "ready",
  "current_status": "out_for_delivery"
}
```

### 2.3 Assign Delivery Partner

**Endpoint:** `POST /api/v1/admin/orders/{order_id}/assign-delivery`

**Description:** Assign a specific delivery partner to an order. Works for both standard and grocery orders.

**Request Body:**
```json
{
  "delivery_partner_id": 14771,
  "order_system": "standard"
}
```

**Response Example:**
```json
{
  "success": true,
  "message": "Delivery partner assigned successfully",
  "order_id": 1001,
  "order_system": "standard",
  "delivery_partner_id": 14771,
  "delivery_partner_name": "Mike Wilson",
  "order_status": "assigned"
}
```

---

## 📈 3. Analytics & Reporting Service

### 3.1 Business Performance Analytics

**Endpoint:** `GET /api/v1/admin/analytics/businesses`

**Description:** Comprehensive business analytics designed for Power BI integration. Provides sales performance, item analytics, and platform summary statistics with full database schema compatibility.

**Query Parameters:**
- `start_date` (string, optional): Filter analytics from this date (YYYY-MM-DD format)
- `end_date` (string, optional): Filter analytics until this date (YYYY-MM-DD format)
- `business_type` (string, optional): Filter by business type code (e.g., 'R01', 'R02')

**Database Schema Integration:**
- ✅ **Fixed Table Names**: Uses correct `menuItems` and `GroceryItems` tables
- ✅ **Fixed Column Names**: Uses `item_category` instead of `category`
- ✅ **Collation Compatibility**: Resolved MySQL collation conflicts with explicit `COLLATE utf8mb4_general_ci`
- ✅ **Dual Item Support**: Handles both restaurant menu items and grocery items seamlessly

**Response Structure:**
```json
{
  "success": true,
  "message": "Business analytics retrieved successfully",
  "analytics_period": {
    "date_from": "2025-09-01",
    "date_to": "2025-09-26",
    "business_type_filter": "R02"
  },
  "platform_summary": {
    "total_businesses": 9,
    "active_businesses": 8,
    "paid_businesses": 2,
    "total_orders": 7,
    "total_gmv": 714.6,
    "total_revenue": 714.6,
    "platform_aov": 102.09,
    "unique_customers": 4
  },
  "business_performance": [
    {
      "business_id": "KIR147712008250351",
      "business_name": "DILLI GALLI",
      "business_type": "R02",
      "business_type_name": "Food_and_Beverage",
      "business_category": "Restaurant",
      "level": "sub",
      "master": "KIR147712008250306",
      "city": "Sri City",
      "state": "Andhra Pradesh",
      "revenue_metrics": {
        "total_orders": 1,
        "gross_merchandise_value": 0.0,
        "total_revenue": 0.0,
        "average_order_value": 0.0,
        "total_discounts": 0.0,
        "total_wallet_savings": 0.0
      },
      "order_status_breakdown": {
        "pending": 0,
        "confirmed": 0,
        "preparing": 0,
        "ready": 0,
        "out_for_delivery": 0,
        "completed": 1,
        "cancelled": 0
      },
      "order_type_breakdown": {
        "delivery": 1,
        "pickup": 0,
        "dine_in": 0
      },
      "performance_metrics": {
        "completion_rate": 100.0,
        "cancellation_rate": 0.0
      },
      "business_registration_date": "2025-08-20T10:23:55",
      "business_status": "Active",
      "payment_status": "Pending"
    }
  ],
  "item_performance": [
    {
      "menu_item_id": 123,
      "item_name": "Chicken Biryani",
      "category": "Main Course",
      "price": 250.0,
      "business_id": "KIR147712008250351",
      "business_name": "DILLI GALLI",
      "business_type": "R02",
      "sales_metrics": {
        "total_quantity_sold": 15,
        "total_orders_with_item": 8,
        "total_item_revenue": 3750.0,
        "average_selling_price": 250.0,
        "overall_rank": 1,
        "rank_in_category": 1
      }
    }
  ]
}
```

**Power BI Integration Features:**
- **Sales & Revenue Performance**: Total revenue, GMV, AOV, discounts, and savings analytics
- **Order Status Funnel**: Complete breakdown of order statuses for operational insights
- **Order Type Analysis**: Delivery vs pickup vs dine-in performance
- **Item Performance Rankings**: Most selling items with category-wise rankings
- **Business Hierarchy Support**: Master/sub-business relationship analytics
- **Performance Metrics**: Completion rates, cancellation rates, and efficiency metrics

**Recent Fixes & Improvements:**
- ✅ **Database Schema Compatibility**: Fixed table name issues (`menu_items` → `menuItems`)
- ✅ **Column Name Corrections**: Updated to use `item_category` instead of `category`
- ✅ **Collation Resolution**: Fixed MySQL collation conflicts in JOIN operations
- ✅ **Enhanced Error Handling**: Comprehensive error logging and user-friendly responses
- ✅ **Query Optimization**: Improved performance with proper indexing and collation

---

## 🚚 4. Delivery Provider Management Service

### 3.1 List All Delivery Providers

**Endpoint:** `GET /api/v1/admin/delivery-providers`

**Description:** Retrieve a list of all registered delivery partners with their performance statistics.

**Query Parameters:**
- `page` (int, optional): Page number (default: 1)
- `limit` (int, optional): Items per page (default: 20, max: 100)

**Response Example:**
```json
{
  "success": true,
  "message": "Delivery providers retrieved successfully",
  "pagination": {
    "total_providers": 85,
    "current_page": 1,
    "per_page": 20,
    "total_pages": 5,
    "has_next_page": true,
    "has_prev_page": false
  },
  "providers": [
    {
      "provider_id": 14771,
      "name": "Mike Wilson",
      "phone": "+1234567890",
      "email": "mike@example.com",
      "delivery_phone": "+1234567890",
      "vehicle_type": "motorcycle",
      "registered_at": "2025-08-15T10:30:00Z",
      "total_deliveries": 156,
      "completed_deliveries": 142,
      "status": "Available"
    }
  ]
}
```

**Status Values:**
- `Available`: Partner is online and available for new orders
- `Busy`: Partner has active orders in progress
- `Offline`: Partner is not currently active

### 3.2 Get Delivery Provider Details

**Endpoint:** `GET /api/v1/admin/delivery-providers/{provider_id}`

**Description:** Get detailed information about a specific delivery provider.

**Response Example:**
```json
{
  "success": true,
  "message": "Delivery provider details retrieved successfully",
  "provider": {
    "provider_id": 14771,
    "display_name": "Mike Wilson",
    "first_name": "Mike",
    "last_name": "Wilson",
    "mobile_number": "+1234567890",
    "email": "mike@example.com",
    "delivery_phone": "+1234567890",
    "vehicle_type": "motorcycle",
    "license_number": "DL123456789",
    "status": "Active",
    "created_at": "2025-08-15T10:30:00Z",
    "updated_at": "2025-09-26T12:00:00Z"
  }
}
```

---

## 🔧 Implementation Details

### Database Integration

The admin services integrate with the existing Kirazee database schema with full compatibility:

#### Core Tables
- **businesses** table for business management
- **orders** and **Groceries_orders** tables for order management  
- **delivery_partner** and **registrations** tables for provider management
- **Grocery_deliver_details** table for grocery delivery assignments

#### Item Tables (Fixed Schema Issues)
- **menuItems** table for restaurant menu items (primary key: `item_id`)
- **GroceryItems** table for grocery items (primary key: `item_id`)
- **order_items** table for order item relationships

#### Schema Corrections Applied
- **Table Names**: Fixed `menu_items` → `menuItems`
- **Column Names**: Fixed `category` → `item_category`
- **Collation**: Added `COLLATE utf8mb4_general_ci` for JOIN compatibility
- **Primary Keys**: Corrected to use `item_id` for item table relationships

### Error Handling

All endpoints include comprehensive error handling:

- **400 Bad Request**: Invalid parameters or request data
- **404 Not Found**: Resource not found
- **500 Internal Server Error**: Server-side errors with detailed logging

### Performance Considerations

- **Pagination**: All list endpoints support pagination to handle large datasets
- **Optimized Queries**: Uses efficient SQL queries with proper JOINs and indexing
- **Connection Management**: Proper database connection handling with context managers
- **Collation Handling**: Explicit collation specifications for cross-table compatibility
- **Query Limits**: Analytics limited to top 100 items for performance optimization
- **Error Recovery**: Comprehensive error handling with detailed logging

### Security Features

- **Input Validation**: All inputs are validated and sanitized
- **SQL Injection Prevention**: Uses parameterized queries
- **Admin Authorization**: Requires admin-level authentication (to be implemented)

---

## 🚀 Usage Examples

### Example 1: Get All Active Businesses
```bash
GET /api/v1/admin/businesses?status=active&limit=50
```

### Example 2: Find Orders by Status
```bash
GET /api/v1/admin/orders?status=confirmed&page=2
```

### Example 3: Update Order Status
```bash
PATCH /api/v1/admin/orders/1001/status
Content-Type: application/json

{
  "new_status": "delivered",
  "order_system": "standard"
}
```

### Example 4: Assign Delivery Partner
```bash
POST /api/v1/admin/orders/1001/assign-delivery
Content-Type: application/json

{
  "delivery_partner_id": 14771,
  "order_system": "standard"
}
```

### Example 5: Deactivate Business
```bash
DELETE /api/v1/admin/businesses/KIR123456789
```

---

## 📝 Notes

1. **Business Hierarchy**: The services maintain compatibility with the existing business hierarchy system (master/sub-business relationships).

2. **Dual Order Systems**: Full support for both standard restaurant orders and grocery orders with unified management interface.

3. **Real-time Updates**: Changes made through admin endpoints immediately reflect in the live system.

4. **Audit Trail**: All admin actions are logged for audit purposes.

5. **Extensibility**: The service architecture allows for easy addition of new admin features and endpoints.

6. **Database Schema Compatibility**: All recent database schema issues have been resolved, ensuring full compatibility with existing Kirazee database structure.

7. **Collation Resolution**: MySQL collation conflicts have been fixed with explicit collation specifications in all JOIN operations.

8. **Power BI Ready**: Analytics endpoint provides structured data perfect for business intelligence integration.

---

## 🔮 Future Enhancements

- **Real-time Dashboard**: WebSocket integration for live updates
- **Advanced Analytics**: Predictive analytics and machine learning insights
- **Bulk Operations**: Batch processing for multiple records
- **Role-based Access**: Different admin permission levels
- **API Rate Limiting**: Throttling for admin endpoints
- **Export Functionality**: CSV/Excel export capabilities
- **Enhanced Power BI Integration**: Custom connectors and automated refresh
- **Real-time Monitoring**: Live order tracking and performance dashboards
- **Mobile Admin App**: Native mobile application for admin management
- **Automated Reporting**: Scheduled report generation and distribution
