from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.db.models import Sum, Count, Q, F, FloatField
from django.db.models.functions import TruncDate, TruncDay, TruncWeek, TruncMonth
from django.utils import timezone
from django.db import connection
import logging

logger = logging.getLogger(__name__)

class RevenueTrendView(APIView):
    """
    Enhanced revenue trend analytics with comprehensive business statistics
    GET /api/v1/admin/analytics/revenue-trend/
    Supports daily, weekly, monthly aggregation
    Includes complete order status, order type, and business-level analytics
    """
    permission_classes = []
    
    def get(self, request):
        """Get comprehensive revenue trend data with business analytics"""
        try:
            # Get query parameters
            period = request.query_params.get('period', 'daily')  # daily, weekly, monthly
            days = int(request.query_params.get('days', 30))  # Default last 30 days
            include_business_details = request.query_params.get('include_business_details', 'true').lower() == 'true'
            
            # Validate period
            if period not in ['daily', 'weekly', 'monthly']:
                return Response({
                    'success': False,
                    'message': 'Invalid period. Use daily, weekly, or monthly',
                    'data': None
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Validate days
            if days > 365:
                days = 365  # Limit to 1 year max
            
            # Calculate start date
            start_date = timezone.now() - timezone.timedelta(days=days)
            
            # Determine truncation function based on period
            if period == 'daily':
                date_trunc = 'DATE(o.created_at)'
                date_format = '%Y-%m-%d'
            elif period == 'weekly':
                date_trunc = 'DATE_FORMAT(o.created_at, "%Y-%u")'  # Year-Week format
                date_format = '%Y-W%U'
            else:  # monthly
                date_trunc = 'DATE_FORMAT(o.created_at, "%Y-%m")'  # Year-Month format
                date_format = '%Y-%m'
            
            with connection.cursor() as cursor:
                # Build comprehensive revenue trend query
                cursor.execute(f"""
                    SELECT 
                        {date_trunc} as period_date,
                        COALESCE(SUM(o.final_amount), 0) as revenue,
                        COUNT(DISTINCT o.order_id) as orders,
                        COUNT(DISTINCT o.user_id) as unique_customers,
                        COALESCE(AVG(o.final_amount), 0) as avg_order_value,
                        COUNT(DISTINCT CASE WHEN o.status = 'pending' THEN o.order_id END) as pending_orders,
                        COUNT(DISTINCT CASE WHEN o.status = 'confirmed' THEN o.order_id END) as confirmed_orders,
                        COUNT(DISTINCT CASE WHEN o.status = 'preparing' THEN o.order_id END) as preparing_orders,
                        COUNT(DISTINCT CASE WHEN o.status = 'ready' THEN o.order_id END) as ready_orders,
                        COUNT(DISTINCT CASE WHEN o.status = 'assigned' THEN o.order_id END) as assigned_orders,
                        COUNT(DISTINCT CASE WHEN o.status = 'out_for_delivery' THEN o.order_id END) as out_for_delivery_orders,
                        COUNT(DISTINCT CASE WHEN o.status = 'delivered' THEN o.order_id END) as delivered_orders,
                        COUNT(DISTINCT CASE WHEN o.status = 'completed' THEN o.order_id END) as completed_orders,
                        COUNT(DISTINCT CASE WHEN o.status = 'cancelled' THEN o.order_id END) as cancelled_orders,
                        COALESCE(SUM(CASE WHEN o.status IN ('delivered', 'completed') THEN o.final_amount ELSE 0 END), 0) as actual_revenue
                    FROM orders o
                    WHERE o.created_at >= DATE_SUB(CURDATE(), INTERVAL {days} DAY)
                    GROUP BY {date_trunc}
                    ORDER BY period_date ASC
                """)
                
                results = cursor.fetchall()
                
                # Format trend data
                trend_data = []
                total_revenue = 0
                total_orders = 0
                total_actual_revenue = 0
                
                for row in results:
                    (period_date, revenue, orders, unique_customers, avg_order_value,
                     pending_orders, confirmed_orders, preparing_orders, ready_orders, assigned_orders,
                     out_for_delivery_orders, delivered_orders, completed_orders, cancelled_orders,
                     actual_revenue) = row
                    
                    trend_data.append({
                        'period': period_date,
                        'revenue': float(revenue),
                        'orders': orders,
                        'unique_customers': unique_customers,
                        'avg_order_value': float(avg_order_value) if avg_order_value else 0,
                        'order_status_breakdown': {
                            'pending': pending_orders,
                            'confirmed': confirmed_orders,
                            'preparing': preparing_orders,
                            'ready': ready_orders,
                            'assigned': assigned_orders,
                            'out_for_delivery': out_for_delivery_orders,
                            'delivered': delivered_orders,
                            'completed': completed_orders,
                            'cancelled': cancelled_orders
                        },
                        'revenue_breakdown': {
                            'total_revenue': float(revenue),
                            'actual_revenue': float(actual_revenue)
                        }
                    })
                    
                    total_revenue += float(revenue)
                    total_orders += orders
                    total_actual_revenue += float(actual_revenue)
                
                # Get business-level details if requested
                business_details = []
                if include_business_details:
                    cursor.execute(f"""
                        SELECT 
                            b.business_id,
                            b.businessName,
                            b.businessCategory,
                            b.businessType,
                            COALESCE(SUM(o.final_amount), 0) as total_revenue,
                            COUNT(DISTINCT o.order_id) as total_orders,
                            COUNT(DISTINCT o.user_id) as unique_customers,
                            COALESCE(AVG(o.final_amount), 0) as avg_order_value,
                            COUNT(DISTINCT CASE WHEN o.status = 'pending' THEN o.order_id END) as pending_orders,
                            COUNT(DISTINCT CASE WHEN o.status = 'confirmed' THEN o.order_id END) as confirmed_orders,
                            COUNT(DISTINCT CASE WHEN o.status = 'preparing' THEN o.order_id END) as preparing_orders,
                            COUNT(DISTINCT CASE WHEN o.status = 'ready' THEN o.order_id END) as ready_orders,
                            COUNT(DISTINCT CASE WHEN o.status = 'assigned' THEN o.order_id END) as assigned_orders,
                            COUNT(DISTINCT CASE WHEN o.status = 'out_for_delivery' THEN o.order_id END) as out_for_delivery_orders,
                            COUNT(DISTINCT CASE WHEN o.status = 'delivered' THEN o.order_id END) as delivered_orders,
                            COUNT(DISTINCT CASE WHEN o.status = 'completed' THEN o.order_id END) as completed_orders,
                            COUNT(DISTINCT CASE WHEN o.status = 'cancelled' THEN o.order_id END) as cancelled_orders,
                            COALESCE(SUM(CASE WHEN o.status IN ('delivered', 'completed') THEN o.final_amount ELSE 0 END), 0) as actual_revenue
                        FROM businesses b
                        LEFT JOIN orders o ON b.business_id = o.business_id
                        WHERE (o.created_at >= DATE_SUB(CURDATE(), INTERVAL {days} DAY) OR o.created_at IS NULL)
                        GROUP BY b.business_id, b.businessName, b.businessCategory, b.businessType
                        HAVING total_orders > 0 OR total_revenue > 0
                        ORDER BY total_revenue DESC
                        LIMIT 20
                    """)
                    
                    business_results = cursor.fetchall()
                    
                    for row in business_results:
                        (business_id, business_name, business_category, business_type, total_revenue, total_orders,
                         unique_customers, avg_order_value, pending_orders, confirmed_orders, preparing_orders,
                         ready_orders, assigned_orders, out_for_delivery_orders, delivered_orders, completed_orders,
                         cancelled_orders, actual_revenue) = row
                        
                        business_details.append({
                            'business_id': business_id,
                            'business_name': business_name,
                            'business_category': business_category,
                            'business_type': business_type,
                            'total_revenue': float(total_revenue),
                            'actual_revenue': float(actual_revenue),
                            'total_orders': total_orders,
                            'unique_customers': unique_customers,
                            'avg_order_value': float(avg_order_value) if avg_order_value else 0,
                            'order_status_breakdown': {
                                'pending': pending_orders,
                                'confirmed': confirmed_orders,
                                'preparing': preparing_orders,
                                'ready': ready_orders,
                                'assigned': assigned_orders,
                                'out_for_delivery': out_for_delivery_orders,
                                'delivered': delivered_orders,
                                'completed': completed_orders,
                                'cancelled': cancelled_orders
                            }
                        })
                
                # Calculate growth metrics
                if len(trend_data) >= 2:
                    latest_revenue = trend_data[-1]['revenue_breakdown']['actual_revenue']
                    previous_revenue = trend_data[-2]['revenue_breakdown']['actual_revenue']
                    revenue_growth = ((latest_revenue - previous_revenue) / previous_revenue * 100) if previous_revenue > 0 else 0
                else:
                    revenue_growth = 0
                
                # Get comparison data (previous period)
                comparison_days = min(days, 30)
                cursor.execute(f"""
                    SELECT 
                        COALESCE(SUM(o.final_amount), 0) as revenue,
                        COUNT(DISTINCT o.order_id) as orders
                    FROM orders o
                    WHERE o.created_at >= DATE_SUB(DATE_SUB(CURDATE(), INTERVAL {days} DAY), INTERVAL {comparison_days} DAY)
                    AND o.created_at < DATE_SUB(CURDATE(), INTERVAL {days} DAY)
                """)
                
                comparison_data = cursor.fetchone()
                comparison_revenue, comparison_orders = comparison_data
                
                return Response({
                    'success': True,
                    'message': 'Comprehensive revenue trend data retrieved successfully',
                    'metadata': {
                        'period': period,
                        'days_analyzed': days,
                        'data_points': len(trend_data),
                        'total_revenue': total_revenue,
                        'total_actual_revenue': total_actual_revenue,
                        'total_orders': total_orders,
                        'revenue_growth_percent': round(revenue_growth, 2),
                        'comparison_period_revenue': float(comparison_revenue) if comparison_revenue else 0,
                        'comparison_period_orders': comparison_orders or 0,
                        'business_analytics_included': include_business_details,
                        'total_businesses_analyzed': len(business_details)
                    },
                    'data': trend_data,
                    'business_details': business_details if include_business_details else None
                }, status=status.HTTP_200_OK)
                
        except Exception as e:
            logger.error(f"Error retrieving comprehensive revenue trend: {str(e)}")
            return Response({
                'success': False,
                'message': f'Error retrieving revenue trend: {str(e)}',
                'data': None
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class CategoryMixView(APIView):
    """
    Category mix analytics for pie/donut charts
    GET /api/v1/admin/analytics/category-mix/
    Shows order distribution by business category
    """
    permission_classes = []
    
    def get(self, request):
        """Get category mix data"""
        try:
            # Get query parameters
            days = int(request.query_params.get('days', 30))
            metric = request.query_params.get('metric', 'orders')  # orders, revenue
            
            # Validate metric
            if metric not in ['orders', 'revenue']:
                return Response({
                    'success': False,
                    'message': 'Invalid metric. Use orders or revenue',
                    'data': None
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Limit days to reasonable range
            days = min(days, 365)
            
            with connection.cursor() as cursor:
                # Determine connection collation for safe JOINs
                detected_collation = 'utf8_general_ci'
                detected_charset = 'utf8'
                try:
                    cursor.execute("SELECT @@collation_connection")
                    row = cursor.fetchone()
                    if row and isinstance(row[0], str):
                        val = row[0]
                        if val.lower().startswith(('utf8', 'utf8mb4')):
                            detected_collation = val
                            detected_charset = 'utf8mb4' if val.lower().startswith('utf8mb4') else 'utf8'
                except Exception:
                    pass
                
                # Query category mix data
                if metric == 'revenue':
                    cursor.execute(f"""
                        SELECT 
                            COALESCE(b.businessCategory, 'Uncategorized') as category,
                            COALESCE(SUM(o.final_amount), 0) as value,
                            COUNT(DISTINCT o.order_id) as orders,
                            COUNT(DISTINCT b.business_id) as business_count
                        FROM orders o
                        LEFT JOIN businesses b ON CONVERT(o.business_id USING {detected_charset}) COLLATE {detected_collation} = CONVERT(b.business_id USING {detected_charset}) COLLATE {detected_collation}
                        WHERE o.created_at >= DATE_SUB(CURDATE(), INTERVAL {days} DAY)
                        AND o.status NOT IN ('cancelled', 'grocery_cancelled')
                        GROUP BY b.businessCategory
                        ORDER BY value DESC
                    """)
                else:  # orders
                    cursor.execute(f"""
                        SELECT 
                            COALESCE(b.businessCategory, 'Uncategorized') as category,
                            COUNT(DISTINCT o.order_id) as value,
                            COALESCE(SUM(o.final_amount), 0) as revenue,
                            COUNT(DISTINCT b.business_id) as business_count
                        FROM orders o
                        LEFT JOIN businesses b ON CONVERT(o.business_id USING {detected_charset}) COLLATE {detected_collation} = CONVERT(b.business_id USING {detected_charset}) COLLATE {detected_collation}
                        WHERE o.created_at >= DATE_SUB(CURDATE(), INTERVAL {days} DAY)
                        AND o.status NOT IN ('cancelled', 'grocery_cancelled')
                        GROUP BY b.businessCategory
                        ORDER BY value DESC
                    """)
                
                results = cursor.fetchall()
                
                # Format data for charts
                category_data = []
                total_value = 0
                
                for row in results:
                    if metric == 'revenue':
                        category, value, orders, business_count = row
                    else:
                        category, value, revenue, business_count = row
                    
                    category_data.append({
                        'category': category or 'Uncategorized',
                        'value': float(value) if metric == 'revenue' else value,
                        'orders': orders if metric == 'revenue' else value,
                        'revenue': float(value) if metric == 'revenue' else float(revenue),
                        'business_count': business_count,
                        'percentage': 0  # Will be calculated below
                    })
                    
                    total_value += float(value) if metric == 'revenue' else value
                
                # Calculate percentages
                for item in category_data:
                    item['percentage'] = round((item['value'] / total_value * 100), 2) if total_value > 0 else 0
                
                # Sort by value descending
                category_data.sort(key=lambda x: x['value'], reverse=True)
                
                return Response({
                    'success': True,
                    'message': 'Category mix data retrieved successfully',
                    'metadata': {
                        'metric': metric,
                        'days_analyzed': days,
                        'total_categories': len(category_data),
                        'total_value': total_value,
                        'top_category': category_data[0]['category'] if category_data else None
                    },
                    'data': category_data
                }, status=status.HTTP_200_OK)
                
        except Exception as e:
            logger.error(f"Error retrieving category mix: {str(e)}")
            return Response({
                'success': False,
                'message': f'Error retrieving category mix: {str(e)}',
                'data': None
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
