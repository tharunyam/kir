from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = 'Fix collation mismatch in Groceries_ProductVariants_1 table'

    def handle(self, *args, **options):
        self.stdout.write('Fixing collation for Groceries_ProductVariants_1 table...')
        
        with connection.cursor() as cursor:
            try:
                # Fix the Groceries_ProductVariants_1 table columns
                sql = """
                    ALTER TABLE Groceries_ProductVariants_1 
                    MODIFY COLUMN sku VARCHAR(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
                    MODIFY COLUMN net_weight_unit VARCHAR(10) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
                    MODIFY COLUMN size VARCHAR(45) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci
                """
                cursor.execute(sql)
                self.stdout.write(self.style.SUCCESS('✓ Successfully fixed Groceries_ProductVariants_1 collation'))
                
                # Verify the changes
                verify_sql = """
                    SELECT COLUMN_NAME, COLLATION_NAME 
                    FROM INFORMATION_SCHEMA.COLUMNS 
                    WHERE TABLE_SCHEMA = DATABASE() 
                      AND TABLE_NAME = 'Groceries_ProductVariants_1'
                      AND COLUMN_NAME IN ('sku', 'net_weight_unit', 'size')
                """
                cursor.execute(verify_sql)
                results = cursor.fetchall()
                
                self.stdout.write('\nVerification:')
                for column_name, collation_name in results:
                    self.stdout.write(f'  {column_name}: {collation_name}')
                
                self.stdout.write(self.style.SUCCESS('\n✓ Collation fix completed successfully!'))
                self.stdout.write('You can now update grocery products without collation errors.')
                
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'✗ Error fixing collation: {str(e)}'))
                raise
