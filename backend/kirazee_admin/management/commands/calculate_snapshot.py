from django.core.management.base import BaseCommand
from django.db import connection
from django.utils import timezone
from kirazee_admin.models import DashboardSnapshot
import logging

logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = 'Calculate and save dashboard metrics snapshot for performance optimization'

    def handle(self, *args, **options):
        """Calculate dashboard metrics and save to snapshot table"""
        self.stdout.write('Starting dashboard snapshot calculation...')
        
        try:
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

                # 1. Revenue and Order Metrics
                cursor.execute("""
                    SELECT 
                        COALESCE(SUM(o.total_amount), 0) as total_gmv,
                        COALESCE(SUM(CASE WHEN o.status IN ('delivered', 'completed') THEN o.final_amount ELSE 0 END), 0) as orders_revenue,
                        COALESCE(AVG(CASE WHEN o.status IN ('delivered', 'completed') THEN o.final_amount ELSE NULL END), 0) as average_order_value,
                        COUNT(DISTINCT o.order_id) as total_orders,
                        COUNT(DISTINCT CASE WHEN o.status IN ('preparing', 'confirmed', 'out_for_delivery', 'travelling') THEN o.order_id END) as active_orders,
                        COUNT(DISTINCT CASE WHEN o.status IN ('pending', 'placed') THEN o.order_id END) as pending_orders,
                        COUNT(DISTINCT CASE WHEN o.status IN ('delivered', 'completed', 'grocery_delivered', 'grocery_picked_up') THEN o.order_id END) as completed_orders,
                        COUNT(DISTINCT CASE WHEN o.status IN ('cancelled', 'grocery_cancelled') THEN o.order_id END) as cancelled_orders,
                        COUNT(DISTINCT o.user_id) as unique_customers
                    FROM orders o
                    INNER JOIN businesses b ON o.business_id = b.business_id
                    WHERE b.paymentstatus = 1
                """)
                
                order_metrics = cursor.fetchone()
                total_gmv, orders_revenue, avg_order_value, total_orders, active_orders, pending_orders, completed_orders, cancelled_orders, unique_customers = order_metrics
                
                # Get grocery orders revenue to add to total
                cursor.execute("""
                    SELECT 
                        COALESCE(SUM(CASE WHEN go.order_status IN ('delivered', 'completed', 'grocery_delivered', 'grocery_picked_up') THEN go.final_amount ELSE 0 END), 0) as grocery_revenue,
                        COUNT(DISTINCT go.order_id) as grocery_orders
                    FROM Groceries_orders go
                    INNER JOIN businesses b ON go.business_id = b.business_id
                    WHERE b.paymentstatus = 1
                """)
                
                grocery_result = cursor.fetchone()
                grocery_revenue = float(grocery_result[0]) if grocery_result and grocery_result[0] else 0
                grocery_orders = int(grocery_result[1]) if grocery_result and grocery_result[1] else 0
                
                # Combine orders and grocery revenue (convert to float)
                orders_revenue_float = float(orders_revenue) if orders_revenue else 0
                total_revenue = orders_revenue_float + grocery_revenue
                # Update total orders to include grocery orders
                total_orders_with_grocery = total_orders + grocery_orders

                # 2. Business Metrics
                cursor.execute(f"""
                    SELECT 
                        COUNT(DISTINCT b.business_id) as total_businesses,
                        COUNT(DISTINCT CASE WHEN b.status = 1 THEN b.business_id END) as active_businesses,
                        COUNT(DISTINCT CASE WHEN b.paymentstatus = 1 THEN b.business_id END) as paid_businesses
                    FROM businesses b
                """)
                
                business_metrics = cursor.fetchone()
                total_businesses, active_businesses, paid_businesses = business_metrics

                # 3. User Metrics
                cursor.execute("""
                    SELECT 
                        COUNT(*) as total_users,
                        COUNT(CASE WHEN is_active = 1 THEN 1 END) as active_users
                    FROM registrations
                """)
                
                user_metrics = cursor.fetchone()
                total_users, active_users = user_metrics

                # 4. Delivery Partner Metrics
                cursor.execute("""
                    SELECT 
                        COUNT(*) as total_delivery_partners,
                        COUNT(CASE WHEN is_available = 1 THEN 1 END) as available_drivers,
                        COUNT(CASE WHEN is_available = 0 THEN 1 END) as busy_drivers
                    FROM delivery_partner
                """)
                
                delivery_metrics = cursor.fetchone()
                total_delivery_partners, available_drivers, busy_drivers = delivery_metrics

                # 5. Calculate Performance Metrics
                completion_rate = (completed_orders / total_orders_with_grocery * 100) if total_orders_with_grocery > 0 else 0
                cancellation_rate = (cancelled_orders / total_orders_with_grocery * 100) if total_orders_with_grocery > 0 else 0

                # 6. Create Snapshot
                snapshot = DashboardSnapshot.objects.create(
                    total_revenue=total_revenue,
                    total_gmv=total_gmv,
                    average_order_value=avg_order_value,
                    total_orders=total_orders_with_grocery,
                    active_orders=active_orders,
                    pending_orders=pending_orders,
                    completed_orders=completed_orders,
                    cancelled_orders=cancelled_orders,
                    active_businesses=active_businesses,
                    total_businesses=total_businesses,
                    paid_businesses=paid_businesses,
                    unique_customers=unique_customers,
                    total_users=total_users,
                    active_users=active_users,
                    active_delivery_partners=available_drivers,
                    available_drivers=available_drivers,
                    busy_drivers=busy_drivers,
                    completion_rate=completion_rate,
                    cancellation_rate=cancellation_rate
                )

                # 7. Clean old snapshots (keep last 7 days)
                cutoff_date = timezone.now() - timezone.timedelta(days=7)
                deleted_count = DashboardSnapshot.objects.filter(created_at__lt=cutoff_date).delete()[0]

                self.stdout.write(
                    self.style.SUCCESS(
                        f'Successfully created dashboard snapshot #{snapshot.id}\n'
                        f'  Revenue: ${total_revenue:,.2f} (Grocery: ${grocery_revenue:,.2f})\n'
                        f'  Orders: {total_orders_with_grocery} (Regular: {total_orders}, Grocery: {grocery_orders})\n'
                        f'  Active Orders: {active_orders}, Pending: {pending_orders}\n'
                        f'  Businesses: {active_businesses}/{total_businesses}\n'
                        f'  Customers: {unique_customers}\n'
                        f'  Drivers: {available_drivers}/{total_delivery_partners}\n'
                        f'  Completion Rate: {completion_rate:.1f}%\n'
                        f'  Cleaned {deleted_count} old snapshots'
                    )
                )

        except Exception as e:
            logger.error(f"Error calculating dashboard snapshot: {str(e)}")
            self.stdout.write(
                self.style.ERROR(f'Error calculating snapshot: {str(e)}')
            )
