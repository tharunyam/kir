from datetime import datetime, timedelta
from django.db import connection
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.http import HttpResponse
import csv
import logging
from io import StringIO
import calendar
from dateutil.relativedelta import relativedelta


logger = logging.getLogger(__name__)


def _parse_bool(val, default=False):
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    return s in {"1", "true", "yes", "y", "on"}


def _get_date_range(period_type, from_date=None, to_date=None):
    """
    Calculate date range based on period type
    period_type: daily, weekly, monthly, quarterly, half_yearly, yearly, custom
    """
    now = datetime.now()
    
    if period_type == 'custom' and from_date and to_date:
        start = datetime.strptime(from_date, '%Y-%m-%d').replace(hour=0, minute=0, second=0, microsecond=0)
        end = datetime.strptime(to_date, '%Y-%m-%d').replace(hour=23, minute=59, second=59, microsecond=999999)
        return start, end
    
    if period_type == 'daily':
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = now.replace(hour=23, minute=59, second=59, microsecond=999999)
    
    elif period_type == 'weekly':
        start = now - timedelta(days=now.weekday())
        start = start.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=7) - timedelta(microseconds=1)
    
    elif period_type == 'monthly':
        # For monthly, get the entire month data
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        last_day = calendar.monthrange(start.year, start.month)[1]
        end = start.replace(day=last_day, hour=23, minute=59, second=59, microsecond=999999)
    
    elif period_type == 'quarterly':
        quarter = (now.month - 1) // 3 + 1
        start_month = (quarter - 1) * 3 + 1
        start = now.replace(month=start_month, day=1, hour=0, minute=0, second=0, microsecond=0)
        end = start + relativedelta(months=3) - timedelta(microseconds=1)
    
    elif period_type == 'half_yearly':
        half_year = 1 if now.month <= 6 else 2
        start_month = 1 if half_year == 1 else 7
        start = now.replace(month=start_month, day=1, hour=0, minute=0, second=0, microsecond=0)
        end = start + relativedelta(months=6) - timedelta(microseconds=1)
    
    elif period_type == 'yearly':
        start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        end = start.replace(month=12, day=31, hour=23, minute=59, second=59, microsecond=999999)
    
    else:
        # Default to today
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1) - timedelta(microseconds=1)
    
    return start, end


class PaymentDetailReportView(APIView):
    """
    Comprehensive payment detail report with order-wise breakdown
    
    GET /api/v1/management/reports/payment-details/
    
    Query Parameters:
    - business_id: required
    - period_type: daily|weekly|monthly|quarterly|half_yearly|yearly|custom
    - from_date: YYYY-MM-DD (required for custom period)
    - to_date: YYYY-MM-DD (required for custom period)
    - include_branches: true/false (default: true for master businesses)
    - export_format: json|csv (default: json)
    """
    
    permission_classes = []
    
    def get(self, request):
        try:
            # Get query parameters
            business_id = request.query_params.get('business_id')
            period_type = request.query_params.get('period_type', 'daily')
            from_date = request.query_params.get('from_date')
            to_date = request.query_params.get('to_date')
            include_branches_param = request.query_params.get('include_branches')
            export_format = request.query_params.get('export_format', 'json').lower()
            
            if not business_id:
                return Response({
                    'success': False,
                    'message': 'business_id is required'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            if period_type == 'custom' and (not from_date or not to_date):
                return Response({
                    'success': False,
                    'message': 'from_date and to_date are required for custom period'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            if export_format not in ['json', 'csv']:
                return Response({
                    'success': False,
                    'message': 'export_format must be json or csv'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Get date range
            start_date, end_date = _get_date_range(period_type, from_date, to_date)
            
            with connection.cursor() as cursor:
                # Get business scope
                cursor.execute("""
                    SELECT business_id, businessName, level, master 
                    FROM businesses 
                    WHERE business_id = %s
                    LIMIT 1
                """, [business_id])
                
                business_row = cursor.fetchone()
                if not business_row:
                    return Response({
                        'success': False,
                        'message': f'Business {business_id} not found'
                    }, status=status.HTTP_404_NOT_FOUND)
                
                base_business_id, base_business_name, base_level, base_master = business_row
                is_master = str(base_level).strip().lower() == "master"
                
                # Get included business IDs
                included_business_ids = [base_business_id]
                include_branches = _parse_bool(include_branches_param, default=is_master)
                
                if include_branches:
                    cursor.execute("""
                        SELECT business_id 
                        FROM businesses 
                        WHERE master = %s
                    """, [base_business_id])
                    branch_rows = cursor.fetchall() or []
                    included_business_ids.extend([r[0] for r in branch_rows])
                
                ids_sql, ids_params = self._build_in_clause(included_business_ids)
                
                # Get payment details from all sources
                payment_details = self._get_payment_details(cursor, ids_sql, ids_params, start_date, end_date)
                
                # Generate summary
                summary = self._generate_summary(payment_details)
                
                # Prepare response data
                response_data = {
                    'success': True,
                    'message': 'Payment detail report retrieved successfully',
                    'metadata': {
                        'business_id': business_id,
                        'business_name': base_business_name,
                        'period_type': period_type,
                        'start_date': start_date.strftime('%d %b %Y'),
                        'end_date': end_date.strftime('%d %b %Y'),
                        'included_business_ids': included_business_ids,
                        'total_orders': len(payment_details)
                    },
                    'summary': summary,
                    'payment_details': payment_details
                }
                
                # Handle export
                if export_format == 'csv':
                    return self._export_csv(response_data, f'payment_details_{business_id}_{period_type}.csv')
                
                return Response(response_data, status=status.HTTP_200_OK)
                
        except Exception as e:
            logger.error(f"Error in payment detail report: {str(e)}")
            return Response({
                'success': False,
                'message': f'Error generating report: {str(e)}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def _build_in_clause(self, values):
        """Return a tuple: (placeholders_sql, params_list). Ensures at least one placeholder."""
        if not values:
            return "%s", ["__NONE__"]
        return ",".join(["%s"] * len(values)), list(values)
    
    def _get_payment_details(self, cursor, ids_sql, ids_params, start_date, end_date):
        """Get payment details from all sources"""
        payment_details = []
        
        # 1. Counter Orders payments
        cursor.execute(f"""
            SELECT 
                bco.order_id,
                bco.token_number,
                'counter_order' as order_type,
                bco.business_id,
                bco.payment_method,
                bco.total_amount as amount,
                bco.status as payment_status,
                bco.created_at,
                bco.updated_at,
                NULL as transaction_id,
                NULL as gateway_response,
                bco.customer_mobile,
                'Counter Order' as platform,
                bco.order_type as service_type
            FROM business_counter_orders bco
            WHERE bco.business_id IN ({ids_sql})
            AND bco.created_at BETWEEN %s AND %s
            ORDER BY bco.created_at DESC
        """, ids_params + [start_date, end_date])
        
        counter_rows = cursor.fetchall()
        for row in counter_rows:
            payment_details.append({
                'order_id': row[0],
                'token_number': str(row[1]) if row[1] else '',
                'order_type': row[2],
                'payment_method': row[4],
                'amount': float(row[5]),
                'payment_status': row[6],
                'created_at': row[7].strftime('%Y-%m-%d %H:%M:%S') if row[7] else None,
                'updated_at': row[8].strftime('%Y-%m-%d %H:%M:%S') if row[8] else None,
                'transaction_id': row[9],
                'gateway_response': row[10],
                'customer_mobile': row[11],
                'platform': row[12],
                'service_type': row[13] if row[13] else None,
                'source_category': self._categorize_payment_method(row[4], 'counter')
            })
        
        # 2. Restaurant Orders payments (Kirazee web and app orders)
        cursor.execute(f"""
            SELECT 
                o.order_id,
                o.order_number,
                'restaurant_order' as order_type,
                o.business_id,
                p.payment_method,
                p.amount,
                p.status as payment_status,
                p.created_at,
                p.updated_at,
                p.transaction_id,
                NULL as gateway_response,
                u.mobileNumber as customer_mobile,
                'Kirazee' as platform,
                o.order_type as service_type
            FROM orders o
            INNER JOIN payments p ON o.order_id = p.order_id
            LEFT JOIN registrations u ON o.user_id = u.user_id
            WHERE o.business_id IN ({ids_sql})
            AND p.created_at BETWEEN %s AND %s
            ORDER BY p.created_at DESC
        """, ids_params + [start_date, end_date])
        
        restaurant_rows = cursor.fetchall()
        for row in restaurant_rows:
            payment_details.append({
                'order_id': row[0],
                'token_number': str(row[1]) if row[1] else '',
                'order_type': row[2],
                'payment_method': row[4],
                'amount': float(row[5]),
                'payment_status': row[6],
                'created_at': row[7].strftime('%Y-%m-%d %H:%M:%S') if row[7] else None,
                'updated_at': row[8].strftime('%Y-%m-%d %H:%M:%S') if row[8] else None,
                'transaction_id': row[9],
                'gateway_response': row[10],
                'customer_mobile': row[11],
                'platform': row[12],
                'service_type': row[13] if row[13] else None,
                'source_category': self._categorize_payment_method(row[4], 'online')
            })
        
        # 3. Grocery Orders payments (Website orders)
        cursor.execute(f"""
            SELECT 
                go.order_id,
                CAST(go.order_id AS CHAR) as order_number,
                'grocery_order' as order_type,
                go.business_id,
                gp.payment_method,
                gp.amount,
                gp.payment_status,
                gp.payment_date as created_at,
                go.updated_at,
                gp.transaction_id,
                NULL as gateway_response,
                u.mobileNumber as customer_mobile,
                'Website' as platform,
                go.order_type as service_type
            FROM Groceries_orders go
            INNER JOIN Groceries_payments gp ON go.order_id = gp.order_id
            LEFT JOIN registrations u ON go.user_id = u.user_id
            WHERE go.business_id IN ({ids_sql})
            AND gp.payment_date BETWEEN %s AND %s
            ORDER BY gp.payment_date DESC
        """, ids_params + [start_date, end_date])
        
        grocery_rows = cursor.fetchall()
        for row in grocery_rows:
            payment_details.append({
                'order_id': row[0],
                'token_number': str(row[1]) if row[1] else '',
                'order_type': row[2],
                'payment_method': row[4],
                'amount': float(row[5]),
                'payment_status': row[6],
                'created_at': row[7].strftime('%Y-%m-%d %H:%M:%S') if row[7] else None,
                'updated_at': row[8].strftime('%Y-%m-%d %H:%M:%S') if row[8] else None,
                'transaction_id': row[9],
                'gateway_response': row[10],
                'customer_mobile': row[11],
                'platform': row[12],
                'service_type': row[13] if row[13] else None,
                'source_category': self._categorize_payment_method(row[4], 'online')
            })
        
        # Sort by created_at descending
        payment_details.sort(key=lambda x: x['created_at'] or '', reverse=True)
        
        return payment_details
    
    def _categorize_payment_method(self, payment_method, source_type):
        """Categorize payment method according to requirements"""
        if not payment_method:
            return 'other'
        
        method = payment_method.lower()
        
        if source_type == 'counter':
            # Counter orders: cash, upi, card
            if method in ['cash']:
                return 'cash'
            elif method in ['upi']:
                return 'upi'
            elif method in ['card', 'credit_card', 'debit_card']:
                return 'card'
            elif method in ['razorpay', 'razorpay_online']:
                return 'online_razorpay'
            else:
                return 'other'
        else:
            # Online orders: online_razorpay, wallet
            if method in ['razorpay', 'razorpay_online', 'online_razorpay']:
                return 'online_razorpay'
            elif method in ['wallet']:
                return 'wallet'
            elif method in ['cash', 'cod']:
                return 'cash'
            elif method in ['upi']:
                return 'upi'
            elif method in ['card', 'credit_card', 'debit_card']:
                return 'card'
            else:
                return 'other'
    
    def _generate_summary(self, payment_details):
        """Generate summary statistics"""
        summary = {
            'grand_total': 0.0,
            'total_orders': len(payment_details),
            'payment_methods_breakdown': {
                'cash': {'count': 0, 'amount': 0.0},
                'upi': {'count': 0, 'amount': 0.0},
                'card': {'count': 0, 'amount': 0.0},
                'online_razorpay': {'count': 0, 'amount': 0.0},
                'wallet': {'count': 0, 'amount': 0.0},
                'other': {'count': 0, 'amount': 0.0}
            },
            'source_breakdown': {
                'counter_orders': {'count': 0, 'amount': 0.0},
                'online_orders': {'count': 0, 'amount': 0.0}
            },
            'platform_breakdown': {},
            'status_breakdown': {
                'success': {'count': 0, 'amount': 0.0},
                'pending': {'count': 0, 'amount': 0.0},
                'failed': {'count': 0, 'amount': 0.0},
                'cancelled': {'count': 0, 'amount': 0.0},
                'paid': {'count': 0, 'amount': 0.0},
                'other': {'count': 0, 'amount': 0.0}
            }
        }
        
        for payment in payment_details:
            amount = payment['amount']
            method = payment['source_category']
            status = payment['payment_status']
            platform = payment['platform']
            order_type = payment['order_type']
            
            # Grand total
            summary['grand_total'] += amount
            
            # Payment method breakdown
            if method in summary['payment_methods_breakdown']:
                summary['payment_methods_breakdown'][method]['count'] += 1
                summary['payment_methods_breakdown'][method]['amount'] += amount
            
            # Source breakdown (counter vs online)
            if order_type == 'counter_order':
                summary['source_breakdown']['counter_orders']['count'] += 1
                summary['source_breakdown']['counter_orders']['amount'] += amount
            else:
                summary['source_breakdown']['online_orders']['count'] += 1
                summary['source_breakdown']['online_orders']['amount'] += amount
            
            # Platform breakdown
            if platform not in summary['platform_breakdown']:
                summary['platform_breakdown'][platform] = {'count': 0, 'amount': 0.0}
            summary['platform_breakdown'][platform]['count'] += 1
            summary['platform_breakdown'][platform]['amount'] += amount
            
            # Status breakdown
            status_key = status.lower() if status else 'unknown'
            if status_key not in summary['status_breakdown']:
                status_key = 'other'
            summary['status_breakdown'][status_key]['count'] += 1
            summary['status_breakdown'][status_key]['amount'] += amount
        
        return summary
    
    def _export_csv(self, data, filename):
        """Export data to CSV format with professional formatting"""
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        
        writer = csv.writer(response)
        
        # Add BOM for proper UTF-8 encoding in Excel
        response.write('\ufeff')
        
        # Write main title with emphasis
        writer.writerow(['PAYMENT DETAIL REPORT'])
        writer.writerow(['ORDER-WISE BREAKDOWN'])
        writer.writerow([])
        
        # Business information with emphasized headers
        writer.writerow(['BUSINESS INFORMATION'])
        writer.writerow(['Business Name:', data['metadata']['business_name']])
        writer.writerow(['Period:', data['metadata']['period_type'].upper()])
        writer.writerow(['Date Range:', f"{data['metadata']['start_date']} to {data['metadata']['end_date']}"])
        writer.writerow(['Total Orders:', data['metadata']['total_orders']])
        writer.writerow(['Grand Total:', f"{data['summary']['grand_total']:,.2f}"])
        writer.writerow([])
        
        # Payment methods summary with emphasized headers
        writer.writerow(['PAYMENT METHODS SUMMARY'])
        writer.writerow(['Payment Method', 'Order Count', 'Total Amount', 'Percentage'])
        for method, stats in data['summary']['payment_methods_breakdown'].items():
            if stats['count'] > 0:
                percentage = (stats['amount'] / data['summary']['grand_total'] * 100) if data['summary']['grand_total'] > 0 else 0
                writer.writerow([method.title(), stats['count'], f"{stats['amount']:,.2f}", f"{percentage:.1f}%"])
        writer.writerow([])
        
        # Source breakdown with emphasized headers
        writer.writerow(['SOURCE BREAKDOWN'])
        writer.writerow(['Source', 'Order Count', 'Total Amount'])
        for source, stats in data['summary']['source_breakdown'].items():
            if stats['count'] > 0:
                writer.writerow([source.replace('_', ' ').title(), stats['count'], f"{stats['amount']:,.2f}"])
        writer.writerow([])
        
        # Platform breakdown with emphasized headers
        writer.writerow(['PLATFORM BREAKDOWN'])
        writer.writerow(['Platform', 'Order Count', 'Total Amount'])
        for platform, stats in data['summary']['platform_breakdown'].items():
            if stats['count'] > 0:
                writer.writerow([platform, stats['count'], f"{stats['amount']:,.2f}"])
        writer.writerow([])
        
        # Order-wise details with emphasized headers
        writer.writerow(['ORDER-WISE PAYMENT DETAILS'])
        writer.writerow([
            'Date & Time', 'Order ID', 'Token Number', 'Order Type', 'Business ID', 'Platform',
            'Payment Method', 'Category', 'Amount', 'Payment Status', 
            'Transaction ID', 'Customer Mobile', 'Service Type'
        ])
        
        # Write each order details
        for payment in data['payment_details']:
            # Format date properly as DD MMM YYYY HH:MM:SS
            formatted_date = ''
            if payment['created_at']:
                try:
                    from datetime import datetime
                    # Parse the date string and format it exactly as requested
                    date_obj = datetime.strptime(payment['created_at'], '%Y-%m-%d %H:%M:%S')
                    formatted_date = date_obj.strftime('%d %b %Y %H:%M:%S')
                except ValueError:
                    try:
                        # Try alternative format if needed
                        date_obj = datetime.fromisoformat(payment['created_at'].replace('Z', '+00:00'))
                        formatted_date = date_obj.strftime('%d %b %Y %H:%M:%S')
                    except:
                        # If all else fails, return the original string
                        formatted_date = payment['created_at']
            
            writer.writerow([
                formatted_date,
                payment['order_id'],
                payment['token_number'] or '',
                payment['order_type'],
                payment['platform'],
                payment['payment_method'] or '',
                payment['source_category'],
                f"{payment['amount']:,.2f}",
                payment['payment_status'] or '',
                payment['transaction_id'] or '',
                payment['customer_mobile'] or '',
                payment['service_type'] or ''
            ])
        
        return response
