# Kirazee Admin Dashboard Summary API

## Overview

The Admin Dashboard Summary API provides a comprehensive, single-endpoint solution for retrieving all key performance indicators (KPIs) and operational metrics required for the main admin dashboard view. This endpoint consolidates data from multiple database tables to deliver essential business intelligence in one optimized API call.

## API Endpoint

**URL:** `GET /api/v1/admin/dashboard/summary`  
**Method:** GET  
**Authentication:** Admin Role Required (currently disabled for development)  
**Content-Type:** application/json

## Response Schema

The API returns a comprehensive JSON response with the following structure:

```json
{
  "success": true,
  "message": "Dashboard summary retrieved successfully",
  "kpi_metrics": {
    "total_revenue": 15750.50,
    "total_orders": 156,
    "active_businesses": 12,
    "unique_customers": 89,
    "average_order_value": 101.03,
    "active_delivery_partners": 8
  },
  "business_stats": {
    "total_business_count": 15,
    "non_verified_count": 3,
    "payment_pending_count": 2,
    "active_business_count": 12
  },
  "delivery_fleet_stats": {
    "active_partners_count": 8,
    "in_transit_orders_count": 5,
    "completed_today_count": 23
  },
  "recent_orders": [
    {
      "order_system": "standard",
      "order_id": 1159,
      "order_number": "KIR-1159",
      "business_name": "DILLI GALLI",
      "order_type": "delivery",
      "status": "delivered",
      "final_amount": 245.00,
      "created_at": "2025-09-26 18:30:15"
    }
  ]
}
```

## Data Fields Description

### KPI Metrics
| Field | Type | Description | Calculation Logic |
|-------|------|-------------|-------------------|
| `total_revenue` | float | Total revenue from completed orders | SUM(final_amount) from orders with status 'delivered'/'completed' |
| `total_orders` | integer | Total count of all orders | COUNT(*) from both orders and Groceries_orders tables |
| `active_businesses` | integer | Count of active businesses | COUNT(*) from businesses where status = 1 |
| `unique_customers` | integer | Count of unique customers | COUNT(DISTINCT user_id) from all order tables |
| `average_order_value` | float | Average value per order | total_revenue / total_orders |
| `active_delivery_partners` | integer | Count of available delivery partners | COUNT(*) from delivery_partner where is_available = 1 |

### Business Statistics
| Field | Type | Description |
|-------|------|-------------|
| `total_business_count` | integer | Total businesses registered |
| `non_verified_count` | integer | Businesses pending verification |
| `payment_pending_count` | integer | Businesses with pending payments |
| `active_business_count` | integer | Currently active businesses |

### Delivery Fleet Statistics
| Field | Type | Description |
|-------|------|-------------|
| `active_partners_count` | integer | Available delivery partners |
| `in_transit_orders_count` | integer | Orders currently being delivered |
| `completed_today_count` | integer | Orders completed today |

### Recent Orders
Array of the 10 most recent orders from both standard and grocery systems, including:
- Order system type (standard/grocery)
- Order identification and business details
- Current status and financial information
- Creation timestamp

## Database Integration

The endpoint queries the following tables:
- **orders** - Standard restaurant orders
- **Groceries_orders** - Grocery delivery orders
- **businesses** - Business registration and status
- **delivery_partner** - Delivery partner availability
- **registrations** - Customer information

## Key Features

### ✅ **Dual System Support**
- Combines data from both standard and grocery order systems
- Unified metrics across all business types
- Consistent data format regardless of order source

### ✅ **Optimized Performance**
- Single API call for all dashboard metrics
- Efficient SQL queries with proper JOINs
- Collation compatibility fixes applied

### ✅ **Real-time Data**
- Live operational metrics
- Current delivery partner availability
- Today's completion statistics

### ✅ **Business Intelligence Ready**
- Structured data perfect for dashboard widgets
- Key performance indicators for decision making
- Operational metrics for fleet management

## Usage Examples

### Basic Request
```bash
curl -X GET "https://dev-kirazee.zdotapps.in/api/v1/admin/dashboard/summary" \
  -H "Content-Type: application/json"
```

### Response Handling
```javascript
// Frontend JavaScript example
fetch('/api/v1/admin/dashboard/summary')
  .then(response => response.json())
  .then(data => {
    // Update dashboard widgets
    updateRevenueWidget(data.kpi_metrics.total_revenue);
    updateOrdersWidget(data.kpi_metrics.total_orders);
    updateBusinessStats(data.business_stats);
    updateFleetStatus(data.delivery_fleet_stats);
    updateRecentOrders(data.recent_orders);
  });
```

## Error Handling

### Success Response
- **Status Code:** 200 OK
- **Response:** Complete dashboard data as shown above

### Error Response
- **Status Code:** 500 Internal Server Error
- **Response:**
```json
{
  "success": false,
  "message": "Error retrieving dashboard summary: [error details]"
}
```

## Implementation Details

### Database Queries
The endpoint executes optimized SQL queries including:
- UNION operations for combining order systems
- COALESCE for handling NULL values
- Proper collation handling with `COLLATE utf8mb4_general_ci`
- Efficient JOINs with businesses table

### Performance Considerations
- Minimal database round trips
- Indexed column usage for fast queries
- Proper connection management
- Error logging for monitoring

## Dashboard Integration

This endpoint is specifically designed for admin dashboard integration:

### **Main Dashboard Widgets**
- **Revenue Card:** Display total_revenue and average_order_value
- **Orders Card:** Show total_orders and completion metrics
- **Business Card:** Display active_businesses and verification status
- **Fleet Card:** Show active partners and delivery status

### **Recent Activity Feed**
- Display recent_orders array in chronological order
- Show order status, business name, and amounts
- Link to detailed order management

### **Status Indicators**
- Business verification queue (non_verified_count)
- Payment pending alerts (payment_pending_count)
- Fleet availability status (active_partners_count)

## Future Enhancements

### **Planned Improvements**
- Date range filtering for historical data
- Business type breakdown in metrics
- Delivery partner performance metrics
- Real-time WebSocket updates
- Caching for improved performance

### **Analytics Integration**
- Power BI connector compatibility
- Export functionality for reports
- Trend analysis capabilities
- Custom metric calculations

## Files Structure

```
f:\kirazee\kirazee_admin\
├── dashboard_views.py          # Main dashboard summary implementation
├── urls.py                     # URL routing with dashboard endpoint
├── DASHBOARD_SUMMARY_API.md    # This documentation
└── Kirazee_Admin_Dashboard_API.postman_collection.json  # Postman tests
```

## Testing

Use the provided Postman collection to test the endpoint:
- **Collection:** Kirazee Admin Dashboard API
- **Request:** "Dashboard Summary (All KPIs)"
- **Expected Response:** Complete dashboard data with all metrics

The endpoint provides comprehensive admin dashboard functionality with real-time operational metrics, making it the cornerstone of effective platform management and business intelligence.
