# Django Management Command for Quick Performance Fixes
from django.core.management.base import BaseCommand
from django.db import connection

class Command(BaseCommand):
    help = 'Apply quick performance fixes for reports API'

    def handle(self, *args, **options):
        """Apply immediate performance fixes"""
        
        with connection.cursor() as cursor:
            # Check if indexes exist on orders table
            cursor.execute("SHOW INDEX FROM orders WHERE Key_name LIKE 'idx_%'")
            indexes = [row[2] for row in cursor.fetchall()]
            
            self.stdout.write(f"Current indexes on orders table: {indexes}")
            
            # Apply critical indexes if they don't exist
            if 'idx_orders_created_at_range' not in indexes:
                self.stdout.write("Adding created_at index...")
                cursor.execute("CREATE INDEX idx_orders_created_at_range ON orders (created_at)")
            
            if 'idx_orders_created_at_business_id' not in indexes:
                self.stdout.write("Adding business_id index...")
                cursor.execute("CREATE INDEX idx_orders_created_at_business_id ON orders (created_at, business_id)")
            
            # Check payments table
            cursor.execute("SHOW INDEX FROM payments WHERE Key_name LIKE 'idx_%'")
            payment_indexes = [row[2] for row in cursor.fetchall()]
            
            if 'idx_payments_order_status' not in payment_indexes:
                self.stdout.write("Adding payments index...")
                cursor.execute("CREATE INDEX idx_payments_order_status ON payments (order_id, status)")
        
        self.stdout.write(self.style.SUCCESS('Quick fixes applied successfully!'))
