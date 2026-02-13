from django.db import connection
from datetime import date, datetime
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from .serializers import MenuItemsSerializer, productItemsSerializer
from kirazee_app.models import Business
from business.models import MenuItems, productItems
from django.conf import settings


def _parse_int(value, default=None):
    try:
        return int(value)
    except Exception:
        return default


def _dt_to_iso(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        try:
            return value.isoformat()
        except Exception:
            return str(value)
    if isinstance(value, date):
        try:
            return value.isoformat()
        except Exception:
            return str(value)
    return str(value)


from django.core.files.storage import default_storage

def _abs_item_image(request, raw_path):
    if not raw_path:
        return None
    try:
        s = str(raw_path).strip()
    except Exception:
        return None

    if s.lower().startswith('http://') or s.lower().startswith('https://'):
        return s.replace(' ', '%20')

    # Clean up path by removing potential double prefixes that might exist in DB
    # This ensures we pass a clean relative path to default_storage
    clean_path = s.lstrip('/')
    if clean_path.startswith('kirazee/'):
        clean_path = clean_path[8:]
    if clean_path.startswith('media/'):
        clean_path = clean_path[6:]
        
    # Re-add media/ because default_storage usually expects path relative to root, 
    # but in this project's configuration (likely S3), it might handle it differently.
    # However, based on previous patterns, the DB often stores keys like 'media/...' or just '...'
    # If the file was saved with upload_to='media/...', then 'media/' is part of the name.
    
    # Let's try to trust what's in the DB but ensure it's clean.
    # If the DB path is relative (e.g. 'menuItems/img.jpg'), default_storage.url() will prepend MEDIA_URL.
    # If using S3, it generates the signed URL.
    
    try:
        url = default_storage.url(s)
        # If it returns a local path needing request build, we might need request.build_absolute_uri
        # But default_storage.url usually returns absolute URL for S3 and relative for local.
        if url.startswith('/'):
            return request.build_absolute_uri(url).replace(' ', '%20')
        return url.replace(' ', '%20')
    except Exception:
        # Fallback if storage fails (e.g. file missing)
        return request.build_absolute_uri(settings.MEDIA_URL + s.lstrip('/')).replace(' ', '%20')


def _resolve_scope(request, business_id, business_type):
    include_business_ids = None
    display_name = None
    resolved_type = business_type

    if business_id:
        business = Business.objects.filter(business_id=business_id).first()
        if not business:
            return None, None, None, Response({"error": f"Business with ID {business_id} not found"}, status=status.HTTP_404_NOT_FOUND)

        resolved_type = business.businessType
        display_name = business.businessName
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT b.business_id
                FROM businesses b
                WHERE b.master = %s
                """,
                [business_id]
            )
            sub_rows = cursor.fetchall()
        include_business_ids = [business_id] + [r[0] for r in sub_rows if r and r[0]]
        return resolved_type, display_name, include_business_ids, None

    if not resolved_type:
        return None, None, None, Response({"error": "business_type (or type) is required when business_id is not provided"}, status=status.HTTP_400_BAD_REQUEST)

    master_business = Business.objects.filter(businessType=resolved_type, level='master').first()
    display_name = master_business.businessName if master_business else f"Type {resolved_type}"
    return resolved_type, display_name, None, None


def standardize_category_name(category):
    """
    Standardize category names by:
    1. Trimming whitespace
    2. Converting to Title Case
    3. Handling special cases
    """
    if not category:
        return category
    
    # Trim whitespace and convert to title case
    standardized = category.strip().title()
    print(f"DEBUG - Standardizing '{category}' -> '{standardized}'")
    
    # Handle special cases and corrections
    category_mappings = {
        'Fast Food': 'Fast Food',
        'Fastfood': 'Fast Food',
        'Non/Veg': 'Non-Veg',
        'Non/veg': 'Non-Veg',
        'Nonveg': 'Non-Veg',
        'Veg': 'Veg',
        'Vegetarian': 'Veg',
        'Non-Vegetarian': 'Non-Veg',
        'Bakers': 'Bakery',
        'Baker': 'Bakery',
        'Bakeries': 'Bakery',
        'Sweets': 'Sweets',
        'Sweet': 'Sweets',
        'Desserts': 'Sweets',
        'Dessert': 'Sweets'
    }
    
    result = category_mappings.get(standardized, standardized)
    print(f"DEBUG - Final result: '{result}'")
    return result


@api_view(['GET', 'POST'])
def fetch_categories(request):
    """
    Fetch unique categories for a specific business based on business type
    URL: POST /consumer/fetch-categories?business_id=[value]
    
    1. Check whether it is R01 or R02
    2. If it is R02 then check the menu Items, if it is R01 then check the GroceryItems tables
    3. Fetch the items categories and display list of categories (avoid duplicates) of that only business
    """
    business_id = request.query_params.get('business_id')
    
    if not business_id:
        return Response({
            "error": "business_id is required as query parameter"
        }, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        # Get business details (include closed businesses)
        business = Business.objects.get(business_id=business_id)
        business_type = business.businessType
        
        categories = []
        categories_details = []
        total_categories = 0
        
        if business_type == 'R02':  # Restaurant
            # Fetch categories from both parent business AND all sub-level businesses
            with connection.cursor() as cursor:
                # First, let's see ALL records for this business to understand what's in the database
                cursor.execute("""
                    SELECT item_id, item_name, item_category, status
                    FROM menuItems 
                    WHERE business_id = %s 
                    ORDER BY item_category, item_name
                """, [business_id])
                
                all_items = cursor.fetchall()
                
                print(f"DEBUG - ALL items for business {business_id}:")
                for item in all_items:
                    print(f"  ID: {item[0]}, Name: {item[1]}, Category: '{item[2]}', Status: {item[3]}")
                
                # Get categories from parent business
                cursor.execute("""
                    SELECT DISTINCT item_category
                    FROM menuItems 
                    WHERE business_id = %s 
                    AND item_category IS NOT NULL 
                    AND item_category != '' 
                    AND status = 1
                """, [business_id])
                
                raw_parent_categories = [row[0] for row in cursor.fetchall()]
                print(f"DEBUG - Raw parent categories (no TRIM): {raw_parent_categories}")
                
                # Let's also check if there are items with status = 0
                cursor.execute("""
                    SELECT DISTINCT item_category, status, COUNT(*) as count
                    FROM menuItems 
                    WHERE business_id = %s 
                    AND item_category IS NOT NULL 
                    AND item_category != ''
                    GROUP BY item_category, status
                    ORDER BY item_category, status
                """, [business_id])
                
                category_status = cursor.fetchall()
                print(f"DEBUG - Category status breakdown:")
                for cat_stat in category_status:
                    print(f"  Category: '{cat_stat[0]}', Status: {cat_stat[1]}, Count: {cat_stat[2]}")
                
                # Get categories from parent business
                cursor.execute("""
                    SELECT DISTINCT TRIM(item_category) as item_category
                    FROM menuItems 
                    WHERE business_id = %s 
                    AND item_category IS NOT NULL 
                    AND TRIM(item_category) != ''
                """, [business_id])
                
                parent_categories = [row[0] for row in cursor.fetchall()]
                print(f"DEBUG - Parent categories for {business_id}: {parent_categories}")
                
                # Get categories from all sub-level businesses
                cursor.execute("""
                    SELECT DISTINCT TRIM(m.item_category) as item_category
                    FROM menuItems m
                    JOIN businesses b ON m.business_id = b.business_id
                    WHERE b.master = %s 
                    AND m.item_category IS NOT NULL 
                    AND TRIM(m.item_category) != ''
                """, [business_id])
                
                sub_categories = [row[0] for row in cursor.fetchall()]
                print(f"DEBUG - Sub categories for {business_id}: {sub_categories}")
                
                # Combine both parent and sub-level categories
                all_raw_categories = parent_categories + sub_categories
                print(f"DEBUG - All raw categories: {all_raw_categories}")
                
                standardized_categories = [standardize_category_name(cat) for cat in all_raw_categories if cat]
                # Deduplicate and sort
                categories = sorted(list(set(standardized_categories)))
                print(f"DEBUG - Final unique categories: {categories}")
                total_categories = len(categories)
                
        elif business_type == 'R01':  # Grocery
            # Fetch categories from both parent business AND all sub-level businesses
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT DISTINCT uc.category_id, TRIM(uc.category_name) as category_name, uc.parent_category_id, uc.category_image
                    FROM category_mapping cm
                    JOIN universal_Categories uc ON cm.category_id = uc.category_id
                    WHERE cm.business_id = %s
                    AND cm.is_active = 1
                    AND uc.category_name IS NOT NULL
                    AND TRIM(uc.category_name) != ''
                """, [business_id])
                parent_rows = cursor.fetchall()

                cursor.execute("""
                    SELECT DISTINCT uc.category_id, TRIM(uc.category_name) as category_name, uc.parent_category_id, uc.category_image
                    FROM category_mapping cm
                    JOIN universal_Categories uc ON cm.category_id = uc.category_id
                    JOIN businesses b ON cm.business_id = b.business_id
                    WHERE b.master = %s
                    AND cm.is_active = 1
                    AND uc.category_name IS NOT NULL
                    AND TRIM(uc.category_name) != ''
                """, [business_id])
                sub_rows = cursor.fetchall()

                all_rows = parent_rows + sub_rows

                by_id = {}
                mapped_category_ids = set()
                for row in all_rows:
                    if not row or row[0] is None:
                        continue
                    category_id = int(row[0])
                    category_name = row[1]
                    parent_category_id = row[2] if len(row) > 2 else None
                    category_image = row[3] if len(row) > 3 else None
                    if not category_name:
                        continue
                    mapped_category_ids.add(category_id)
                    by_id[category_id] = {
                        "category_id": category_id,
                        "category_name": standardize_category_name(category_name),
                        "parent_category_id": parent_category_id,
                        "category_image": _abs_item_image(request, category_image),
                        "sub_categories": []
                    }

                missing_parent_ids = set()
                for entry in by_id.values():
                    pid = entry.get('parent_category_id')
                    if pid in (None, ''):
                        continue
                    try:
                        pid_int = int(pid)
                    except Exception:
                        continue
                    if pid_int not in by_id:
                        missing_parent_ids.add(pid_int)

                while missing_parent_ids:
                    placeholders = ','.join(['%s'] * len(missing_parent_ids))
                    cursor.execute(f"""
                        SELECT uc.category_id, TRIM(uc.category_name) as category_name, uc.parent_category_id, uc.category_image
                        FROM universal_Categories uc
                        WHERE uc.category_id IN ({placeholders})
                        AND uc.category_name IS NOT NULL
                        AND TRIM(uc.category_name) != ''
                    """, list(missing_parent_ids))
                    parent_rows = cursor.fetchall()
                    if not parent_rows:
                        break

                    for row in parent_rows:
                        if not row or row[0] is None:
                            continue
                        cid = int(row[0])
                        cname = row[1]
                        cpid = row[2] if len(row) > 2 else None
                        cimage = row[3] if len(row) > 3 else None
                        if not cname:
                            continue
                        if cid not in by_id:
                            by_id[cid] = {
                                "category_id": cid,
                                "category_name": standardize_category_name(cname),
                                "parent_category_id": cpid,
                                "category_image": _abs_item_image(request, cimage),
                                "sub_categories": []
                            }

                    next_missing = set()
                    for entry in by_id.values():
                        pid = entry.get('parent_category_id')
                        if pid in (None, ''):
                            continue
                        try:
                            pid_int = int(pid)
                        except Exception:
                            continue
                        if pid_int not in by_id:
                            next_missing.add(pid_int)
                    missing_parent_ids = next_missing

                if by_id and mapped_category_ids:
                    cursor.execute("""
                        SELECT b.business_id
                        FROM businesses b
                        WHERE b.master = %s
                    """, [business_id])
                    sub_biz_rows = cursor.fetchall()
                    include_business_ids = [business_id] + [r[0] for r in sub_biz_rows]

                    biz_placeholders = ','.join(['%s'] * len(include_business_ids))
                    cat_placeholders = ','.join(['%s'] * len(mapped_category_ids))

                    cursor.execute(f"""
                        SELECT gp.category_id, TRIM(gp.sub_category) as sub_category
                        FROM Groceries_Products gp
                        WHERE gp.business_id IN ({biz_placeholders})
                        AND gp.category_id IN ({cat_placeholders})
                        AND gp.sub_category IS NOT NULL
                        AND TRIM(gp.sub_category) != ''
                        GROUP BY gp.category_id, TRIM(gp.sub_category)
                    """, include_business_ids + list(mapped_category_ids))
                    subcat_rows = cursor.fetchall()

                    for cat_id, sub_cat in subcat_rows:
                        try:
                            cat_id_int = int(cat_id)
                        except Exception:
                            continue
                        entry = by_id.get(cat_id_int)
                        if entry is None:
                            continue
                        if sub_cat:
                            entry["sub_categories"].append(sub_cat)

                    for entry in by_id.values():
                        entry["sub_categories"] = sorted(list(set([sc.strip() for sc in entry["sub_categories"] if sc and sc.strip()])))

                for entry in by_id.values():
                    entry["children"] = []

                roots = []
                for entry in by_id.values():
                    pid = entry.get('parent_category_id')
                    parent = None
                    if pid not in (None, ''):
                        try:
                            parent = by_id.get(int(pid))
                        except Exception:
                            parent = None

                    if parent is None:
                        roots.append(entry)
                    else:
                        parent["children"].append(entry)

                def _sort_tree(nodes):
                    nodes.sort(key=lambda x: x.get('category_name') or '')
                    for n in nodes:
                        children = n.get('children') or []
                        _sort_tree(children)

                _sort_tree(roots)

                categories = roots
                total_categories = len(mapped_category_ids)
        elif business_type == 'R08':  # Fashion
            # Fetch categories from both parent business AND all sub-level businesses
            with connection.cursor() as cursor:
                # Get categories from parent business
                cursor.execute("""
                    SELECT DISTINCT TRIM(uc.category_name) as category_name
                    FROM fashion_products fp
                    LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                    WHERE fp.business_id = %s 
                    AND uc.category_name IS NOT NULL 
                    AND TRIM(uc.category_name) != ''
                """, [business_id])
                
                parent_categories = [row[0] for row in cursor.fetchall()]
                
                # Get categories from all sub-level businesses
                cursor.execute("""
                    SELECT DISTINCT TRIM(uc.category_name) as category_name
                    FROM fashion_products fp
                    LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                    JOIN businesses b ON fp.business_id = b.business_id
                    WHERE b.master = %s 
                    AND uc.category_name IS NOT NULL 
                    AND TRIM(uc.category_name) != ''
                """, [business_id])
                
                sub_categories = [row[0] for row in cursor.fetchall()]
                
                # Combine both parent and sub-level categories
                all_raw_categories = parent_categories + sub_categories
                categories = list(set([standardize_category_name(cat) for cat in all_raw_categories if cat]))
                total_categories = len(categories)
        else:
            return Response({
                "error": f"Unsupported business type: {business_type}. Expected R01 (Grocery), R02 (Restaurant), or R08 (Fashion)"
            }, status=status.HTTP_400_BAD_REQUEST)
        # Determine the source of categories
        with connection.cursor() as cursor:
            if business_type == 'R02':
                # Count parent categories
                cursor.execute("""
                    SELECT COUNT(DISTINCT TRIM(item_category)) 
                    FROM menuItems 
                    WHERE business_id = %s 
                    AND item_category IS NOT NULL 
                    AND TRIM(item_category) != ''
                """, [business_id])
                parent_count = cursor.fetchone()[0]
                
                # Count sub-level categories
                cursor.execute("""
                    SELECT COUNT(DISTINCT TRIM(m.item_category)) 
                    FROM menuItems m
                    JOIN businesses b ON m.business_id = b.business_id
                    WHERE b.master = %s 
                    AND m.item_category IS NOT NULL 
                    AND TRIM(m.item_category) != '' 
                    AND m.status = 1
                """, [business_id])
                sub_count = cursor.fetchone()[0]
            elif business_type == 'R01':
                cursor.execute("""
                    SELECT COUNT(DISTINCT cm.category_id)
                    FROM category_mapping cm
                    JOIN universal_Categories uc ON cm.category_id = uc.category_id
                    WHERE cm.business_id = %s
                    AND cm.is_active = 1
                    AND uc.category_name IS NOT NULL
                    AND TRIM(uc.category_name) != ''
                """, [business_id])
                parent_count = cursor.fetchone()[0]

                cursor.execute("""
                    SELECT COUNT(DISTINCT cm.category_id)
                    FROM category_mapping cm
                    JOIN universal_Categories uc ON cm.category_id = uc.category_id
                    JOIN businesses b ON cm.business_id = b.business_id
                    WHERE b.master = %s
                    AND cm.is_active = 1
                    AND uc.category_name IS NOT NULL
                    AND TRIM(uc.category_name) != ''
                """, [business_id])
                sub_count = cursor.fetchone()[0]
            elif business_type == 'R08':  # Fashion
               # Count parent categories
               cursor.execute("""
                   SELECT COUNT(DISTINCT TRIM(uc.category_name)) 
                   FROM fashion_products fp
                   LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                   WHERE fp.business_id = %s 
                   AND uc.category_name IS NOT NULL 
                   AND TRIM(uc.category_name) != ''
               """, [business_id])
               parent_count = cursor.fetchone()[0]
               
               # Count sub-level categories
               cursor.execute("""
                   SELECT COUNT(DISTINCT TRIM(uc.category_name)) 
                   FROM fashion_products fp
                   LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                   JOIN businesses b ON fp.business_id = b.business_id
                   WHERE b.master = %s 
                   AND uc.category_name IS NOT NULL 
                   AND TRIM(uc.category_name) != ''
               """, [business_id])
               sub_count = cursor.fetchone()[0]
            
            # Determine source based on what we found
            if parent_count > 0 and sub_count > 0:
                source_info = "parent_and_sub_businesses"
            elif parent_count > 0:
                source_info = "parent_business"
            elif sub_count > 0:
                source_info = "sub_level_businesses"
            else:
                source_info = "no_categories_found"
        
        # Sort categories alphabetically after standardization
        if business_type in ('R02', 'R08'):
            categories = sorted(categories)
        elif business_type == 'R01':
            categories = sorted(categories, key=lambda x: x.get('category_name') or '')
        
        if total_categories == 0:
            total_categories = len(categories)

        message = f"Found {total_categories} unique categories"
        if source_info == "sub_level_businesses":
            message += f" from sub-level businesses under {business.businessName}"
        elif source_info == "parent_and_sub_businesses":
            message += f" from {business.businessName} and its sub-level businesses"
        elif source_info == "parent_business":
            message += f" from {business.businessName}"
        elif source_info == "no_categories_found":
            message = f"No categories found for {business.businessName}"
        
        return Response({
            "success": True,
            "business_id": business_id,
            "business_type": business_type,
            "business_name": business.businessName,
            "is_business_open": bool(business.status),
            "categories": categories,
            "total_categories": total_categories,
            "source": source_info,
            "message": message
        }, status=status.HTTP_200_OK)
        
    except Business.DoesNotExist:
        return Response({
            "error": f"Business with ID {business_id} not found or inactive"
        }, status=status.HTTP_404_NOT_FOUND)
    except Exception as e:
        return Response({
            "error": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def popular_items(request):
    """
    Fetch top N most popular items across ALL businesses of given type (R01 / R02),
    including both master and sublevel.
    """
    business_type = request.query_params.get('business_type')
    business_id = request.query_params.get('business_id')
    limit = int(request.query_params.get('limit', 10))  # Default = 10
    
    if not business_type and not business_id:
        return Response({
            "error": "business_type or business_id is required as query parameter"
        }, status=status.HTTP_400_BAD_REQUEST)
    
    if limit > 50:
        limit = 50
    
    try:
        popular_items_list = []

        # When business_id is provided, derive business_type and restrict to that business + its sub-levels
        business = None
        if business_id:
            try:
                business = Business.objects.get(business_id=business_id)
            except Business.DoesNotExist:
                return Response({
                    "error": f"Business with ID {business_id} not found"
                }, status=status.HTTP_404_NOT_FOUND)

            business_type = business.businessType
            display_name = business.businessName

            with connection.cursor() as cursor:
                # Collect sub-level business IDs (include closed businesses)
                cursor.execute("""
                    SELECT b.business_id
                    FROM businesses b
                    WHERE b.master = %s
                """, [business_id])
                sub_rows = cursor.fetchall()

                include_business_ids = [business_id] + [row[0] for row in sub_rows]
                placeholders = ','.join(['%s'] * len(include_business_ids))

                if business_type == 'R02':  # Restaurants for this business and its sub-levels
                    cursor.execute(f"""
                        SELECT 
                            m.item_id,
                            m.business_id,
                            m.item_name,
                            m.item_image,
                            m.item_category,
                            m.item_type,
                            m.original_cost,
                            m.selling_price,
                            COUNT(oi.item_id) as order_count,
                            b.businessName as business_name,
                            b.level as business_level
                        FROM menuItems m
                        LEFT JOIN order_items oi ON m.item_id = oi.item_id
                        LEFT JOIN orders o ON oi.order_id = o.order_id
                        JOIN businesses b ON m.business_id = b.business_id
                        WHERE b.business_id IN ({placeholders})
                          AND (o.status IS NULL OR o.status NOT IN ('cancelled','failed'))
                        GROUP BY m.item_id, m.business_id, m.item_name, m.item_image, 
                                 m.item_category, m.item_type, 
                                 m.original_cost, m.selling_price, b.businessName, b.level
                        ORDER BY order_count DESC, m.item_name ASC
                        LIMIT %s
                    """, include_business_ids + [limit])
                elif business_type == 'R01':  # Grocery for this business and its sub-levels
                    cursor.execute(f"""
                        SELECT 
                            gpv.variant_id AS item_id,
                            gp.business_id,
                            gp.product_name AS item_name,
                            gp.main_image AS item_image,
                            gc.category_name AS item_category,
                            gp.sub_category AS item_type,
                            gpv.original_cost,
                            gpv.selling_price,
                            COUNT(oi.product_item_id) AS order_count,
                            b.businessName AS business_name,
                            b.level AS business_level,
                            CONCAT(
                              gp.product_name,
                              CASE 
                                WHEN gpv.net_weight IS NOT NULL AND gpv.net_weight_unit IS NOT NULL 
                                  THEN CONCAT(' - ', gpv.net_weight, ' ', gpv.net_weight_unit)
                                WHEN gpv.size IS NOT NULL AND gpv.size != '' 
                                  THEN CONCAT(' - ', gpv.size)
                                ELSE ''
                              END
                            ) AS full_name
                        FROM Groceries_ProductVariants_1 gpv
                        JOIN Groceries_Products gp ON gpv.product_id = gp.product_id
                        LEFT JOIN Groceries_Categories gc ON gp.category_id = gc.category_id
                        LEFT JOIN order_items oi ON oi.product_item_id = gpv.variant_id
                        LEFT JOIN orders o ON oi.order_id = o.order_id
                        JOIN businesses b ON gp.business_id = b.business_id
                        WHERE b.business_id IN ({placeholders})
                          AND gpv.is_active = 1
                          AND (o.status IS NULL OR o.status NOT IN ('cancelled','failed'))
                        GROUP BY gpv.variant_id, gp.business_id, gp.product_name, gp.main_image, 
                                 gc.category_name, gp.sub_category, 
                                 gpv.original_cost, gpv.selling_price, b.businessName, b.level
                        ORDER BY order_count DESC, item_name ASC
                        LIMIT %s
                    """, include_business_ids + [limit])
                elif business_type == 'R08':  # Fashion for this business and its sub-levels
                    cursor.execute(f"""
                        SELECT 
                            fpv.variant_id AS item_id,
                            fp.business_id,
                            fp.name AS item_name,
                            fp.main_image AS item_image,
                            uc.category_name AS item_category,
                            fp.subcategory_id AS item_type,
                            fpv.original_cost,
                            fpv.selling_price,
                            COUNT(oi.product_item_id) as order_count,
                            b.businessName as business_name,
                            b.level as business_level,
                            CONCAT(
                              fp.name,
                              CASE 
                                WHEN fpv.size IS NOT NULL AND fpv.size != '' 
                                  THEN CONCAT(' - ', fpv.size)
                                WHEN fpv.color IS NOT NULL AND fpv.color != '' 
                                  THEN CONCAT(' - ', fpv.color)
                                ELSE ''
                              END
                            ) AS full_name
                        FROM fashion_product_variants fpv
                        JOIN fashion_products fp ON fpv.product_id = fp.product_id
                        LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                        LEFT JOIN order_items oi ON oi.product_item_id = fpv.variant_id
                        LEFT JOIN orders o ON oi.order_id = o.order_id
                        JOIN businesses b ON fp.business_id = b.business_id
                        WHERE b.business_id IN ({placeholders})
                          AND fp.is_active = 1
                          AND (o.status IS NULL OR o.status NOT IN ('cancelled','failed'))
                        GROUP BY fpv.variant_id, fp.business_id, fp.name, fp.main_image, 
                                 uc.category_name, fp.subcategory_id, 
                                 fpv.original_cost, fpv.selling_price, b.businessName, b.level
                        ORDER BY order_count DESC, item_name ASC
                        LIMIT %s
                    """, include_business_ids + [limit])
                else:
                    return Response({
                        "error": f"Unsupported business type derived from business_id: {business_type}. Expected R01 (Grocery), R02 (Restaurant), or R08 (Fashion)"
                    }, status=status.HTTP_400_BAD_REQUEST)

                results = cursor.fetchall()

        else:
            # Existing behavior: across ALL businesses of a given type
            # Pick master (for display name) but include both master + sublevel in results
            master_business = Business.objects.filter(
                businessType=business_type, level='master'
            ).first()

            display_name = master_business.businessName if master_business else f"Type {business_type}"

            with connection.cursor() as cursor:
                if business_type == 'R02':  # Restaurants
                    cursor.execute("""
                        SELECT 
                            m.item_id,
                            m.business_id,
                            m.item_name,
                            m.item_image,
                            m.item_category,
                            m.item_type,
                            m.original_cost,
                            m.selling_price,
                            COUNT(oi.item_id) as order_count,
                            b.businessName as business_name,
                            b.level as business_level
                        FROM menuItems m
                        LEFT JOIN order_items oi ON m.item_id = oi.item_id
                        LEFT JOIN orders o ON oi.order_id = o.order_id
                        JOIN businesses b ON m.business_id = b.business_id
                        WHERE b.businessType = %s
                          AND b.level IN ('master','sublevel')
                          AND (o.status IS NULL OR o.status NOT IN ('cancelled','failed'))
                        GROUP BY m.item_id, m.business_id, m.item_name, m.item_image, 
                                 m.item_category, m.item_type, 
                                 m.original_cost, m.selling_price, b.businessName, b.level
                        ORDER BY order_count DESC, m.item_name ASC
                        LIMIT %s
                    """, [business_type, limit])
                
                elif business_type == 'R01':  # Grocery
                    cursor.execute("""
                        SELECT 
                            gpv.variant_id AS item_id,
                            gp.business_id,
                            gp.product_name AS item_name,
                            gp.main_image AS item_image,
                            gc.category_name AS item_category,
                            gp.sub_category AS item_type,
                            gpv.original_cost,
                            gpv.selling_price,
                            COUNT(oi.product_item_id) AS order_count,
                            b.businessName AS business_name,
                            b.level AS business_level,
                            CONCAT(
                              gp.product_name,
                              CASE 
                                WHEN gpv.net_weight IS NOT NULL AND gpv.net_weight_unit IS NOT NULL 
                                  THEN CONCAT(' - ', gpv.net_weight, ' ', gpv.net_weight_unit)
                                WHEN gpv.size IS NOT NULL AND gpv.size != '' 
                                  THEN CONCAT(' - ', gpv.size)
                                ELSE ''
                              END
                            ) AS full_name
                        FROM Groceries_ProductVariants_1 gpv
                        JOIN Groceries_Products gp ON gpv.product_id = gp.product_id
                        LEFT JOIN Groceries_Categories gc ON gp.category_id = gc.category_id
                        LEFT JOIN order_items oi ON oi.product_item_id = gpv.variant_id
                        LEFT JOIN orders o ON oi.order_id = o.order_id
                        JOIN businesses b ON gp.business_id = b.business_id
                        WHERE b.businessType = %s
                          AND b.level IN ('master','sublevel')
                          AND gpv.is_active = 1
                          AND (o.status IS NULL OR o.status NOT IN ('cancelled','failed'))
                        GROUP BY gpv.variant_id, gp.business_id, gp.product_name, gp.main_image, 
                                 gc.category_name, gp.sub_category, 
                                 gpv.original_cost, gpv.selling_price, b.businessName, b.level
                        ORDER BY order_count DESC, item_name ASC
                        LIMIT %s
                    """, [business_type, limit])
                
                elif business_type == 'R08':  # Fashion
                    cursor.execute("""
                        SELECT 
                            fpv.variant_id AS item_id,
                            fp.business_id,
                            fp.name AS item_name,
                            fp.main_image AS item_image,
                            uc.category_name AS item_category,
                            fp.subcategory_id AS item_type,
                            fpv.original_cost,
                            fpv.selling_price,
                            COUNT(oi.product_item_id) as order_count,
                            b.businessName as business_name,
                            b.level as business_level,
                            CONCAT(
                              fp.name,
                              CASE 
                                WHEN fpv.size IS NOT NULL AND fpv.size != '' 
                                  THEN CONCAT(' - ', fpv.size)
                                WHEN fpv.color IS NOT NULL AND fpv.color != '' 
                                  THEN CONCAT(' - ', fpv.color)
                                ELSE ''
                              END
                            ) AS full_name
                        FROM fashion_product_variants fpv
                        JOIN fashion_products fp ON fpv.product_id = fp.product_id
                        LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                        LEFT JOIN order_items oi ON oi.product_item_id = fpv.variant_id
                        LEFT JOIN orders o ON oi.order_id = o.order_id
                        JOIN businesses b ON fp.business_id = b.business_id
                        WHERE b.businessType = %s
                          AND b.level IN ('master','sublevel')
                          AND fp.is_active = 1
                          AND (o.status IS NULL OR o.status NOT IN ('cancelled','failed'))
                        GROUP BY fpv.variant_id, fp.business_id, fp.name, fp.main_image, 
                                 uc.category_name, fp.subcategory_id, 
                                 fpv.original_cost, fpv.selling_price, b.businessName, b.level
                        ORDER BY order_count DESC, item_name ASC
                        LIMIT %s
                    """, [business_type, limit])
                
                else:
                    return Response({
                        "error": f"Unsupported business type: {business_type}. Expected R01 (Grocery), R02 (Restaurant), or R08 (Fashion)"
                    }, status=status.HTTP_400_BAD_REQUEST)

                results = cursor.fetchall()

        # Build base URL once
        base_url = f"{request.scheme}://{request.get_host()}"

        for row in results:
            # Robust image URL normalization to avoid double prefixing
            image_url = None
            raw_path = row[3] if len(row) > 3 else None
            if raw_path:
                s = str(raw_path).strip()
                if s.startswith('http://') or s.startswith('https://'):
                    image_url = s
                else:
                    s = s.replace('/kirazee/media/media/', '/kirazee/media/')
                    s = s.replace('/media/media/', '/media/')
                    if s.startswith('/kirazee/'):
                        image_url = f"{base_url}{s}"
                    elif s.startswith('/media/'):
                        image_url = f"{base_url}/kirazee{s}"
                    elif s.startswith('media/'):
                        image_url = f"{base_url}/kirazee/{s}"
                    else:
                        image_url = f"{base_url}/kirazee/media/{s.lstrip('/')}"

            item_data = {
                "item_id": row[0],
                "business_id": row[1],
                "item_name": row[2],
                "item_image": image_url,
                "item_category": standardize_category_name(row[4]) if row[4] else None,
                "item_type": row[5],
                "original_cost": float(row[6]) if row[6] else 0.0,
                "selling_price": float(row[7]) if row[7] else 0.0,
                "order_count": row[8],
                "business_name": row[9],
                "business_level": row[10],
                "full_name": (row[11] if len(row) > 11 else row[2]),
                "popularity_rank": len(popular_items_list) + 1
            }
            popular_items_list.append(item_data)
    
        total_items = len(popular_items_list)
        items_with_orders = len([i for i in popular_items_list if i['order_count'] > 0])
        items_without_orders = total_items - items_with_orders
        
        response_payload = {
            "success": True,
            "business_type": business_type,
            "business_name": display_name,
            "popular_items": popular_items_list,
            "total_items": total_items,
            "items_with_orders": items_with_orders,
            "items_without_orders": items_without_orders,
            "limit_requested": limit,
            "message": f"Found {total_items} popular items for {display_name}"
        }
        if business:
            response_payload["is_business_open"] = bool(getattr(business, 'status', True))
        return Response(response_payload, status=status.HTTP_200_OK)
    
    except Exception as e:
        return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def new_arrivals(request):
    business_type = (request.query_params.get('business_type') or request.query_params.get('type') or '').strip() or None
    business_id = request.query_params.get('business_id')
    limit = min(_parse_int(request.query_params.get('limit', 20), 20) or 20, 50)
    offset = max(_parse_int(request.query_params.get('offset', 0), 0) or 0, 0)
    days = _parse_int(request.query_params.get('days'), None)

    if not business_id and not business_type:
        resolved_type = 'ALL'
        display_name = 'All Businesses'
        include_business_ids = None
    else:
        resolved_type, display_name, include_business_ids, err = _resolve_scope(request, business_id, business_type)
        if err:
            return err

    try:
        params = []
        if include_business_ids:
            biz_ph = ','.join(['%s'] * len(include_business_ids))
            params.extend(include_business_ids)

        if resolved_type == 'ALL':
            params = []

            sql_r02 = """
                SELECT
                    m.item_id,
                    m.business_id,
                    m.item_name,
                    m.item_image,
                    m.item_category,
                    m.item_type,
                    m.original_cost,
                    m.selling_price,
                    COALESCE(m.updated_at, m.created_at) as sort_dt,
                    'R02' as business_type
                FROM menuItems m
                WHERE COALESCE(m.status, 1) = 1
                  AND COALESCE(m.is_active, 1) = 1
            """
            if days is not None:
                sql_r02 += " AND COALESCE(m.updated_at, m.created_at) >= (NOW() - INTERVAL %s DAY) "
                params.append(days)

            sql_r01 = """
                SELECT
                    gp.product_id,
                    gp.business_id,
                    gp.product_name,
                    gp.main_image,
                    uc.category_name,
                    gp.sub_category,
                    COALESCE(gpv.original_cost, 0),
                    COALESCE(gpv.selling_price, 0),
                    COALESCE(gp.updated_at, gp.created_at) as sort_dt,
                    'R01' as business_type
                FROM Groceries_Products gp
                LEFT JOIN universal_Categories uc ON gp.category_id = uc.category_id
                LEFT JOIN Groceries_ProductVariants_1 gpv ON gp.product_id = gpv.product_id AND COALESCE(gpv.is_active, 1) = 1
                WHERE COALESCE(gp.is_visible, 1) = 1
            """
            if days is not None:
                sql_r01 += " AND COALESCE(gp.updated_at, gp.created_at) >= (NOW() - INTERVAL %s DAY) "
                params.append(days)

            sql_r08 = """
                SELECT
                    fp.product_id,
                    fp.business_id,
                    fp.name,
                    fp.main_image,
                    uc.category_name,
                    fp.subcategory_id,
                    COALESCE(fpv.original_cost, 0),
                    COALESCE(fpv.selling_price, 0),
                    COALESCE(fp.created_at, fp.updated_at, fpv.created_at, fpv.updated_at) as sort_dt,
                    'R08' as business_type
                FROM fashion_products fp
                LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                LEFT JOIN fashion_product_variants fpv ON fpv.product_id = fp.product_id AND COALESCE(fpv.is_active, 1) = 1
                WHERE COALESCE(fp.is_active, 1) = 1
            """
            if days is not None:
                sql_r08 += " AND COALESCE(fp.created_at, fp.updated_at, fpv.created_at, fpv.updated_at) >= (NOW() - INTERVAL %s DAY) "
                params.append(days)

            sql_final = f"""
                SELECT
                    item_id,
                    business_id,
                    item_name,
                    item_image,
                    item_category,
                    item_type,
                    original_cost,
                    selling_price,
                    sort_dt,
                    business_type
                FROM (
                    {sql_r02}
                    UNION ALL
                    {sql_r01}
                    UNION ALL
                    {sql_r08}
                ) u
                ORDER BY sort_dt DESC, item_id DESC
                LIMIT %s OFFSET %s
            """
            params.extend([limit, offset])

        elif resolved_type == 'R02':
            sql = """
                SELECT
                    m.item_id,
                    m.business_id,
                    m.item_name,
                    m.item_image,
                    m.item_category,
                    m.item_type,
                    m.original_cost,
                    m.selling_price,
                    COALESCE(m.updated_at, m.created_at)
                FROM menuItems m
            """
            where = " WHERE COALESCE(m.status, 1) = 1 AND COALESCE(m.is_active, 1) = 1 "
            if include_business_ids:
                where += f" AND m.business_id IN ({biz_ph}) "
            else:
                where += " AND EXISTS (SELECT 1 FROM businesses b WHERE b.business_id = m.business_id AND b.businessType = %s) "
                params.append(resolved_type)
            if days is not None:
                where += " AND COALESCE(m.updated_at, m.created_at) >= (NOW() - INTERVAL %s DAY) "
                params.append(days)
            order = " ORDER BY COALESCE(m.updated_at, m.created_at) DESC, m.item_id DESC "
            sql_final = sql + where + order + " LIMIT %s OFFSET %s "
            params.extend([limit, offset])
        elif resolved_type == 'R01':
            sql = """
                SELECT
                    gp.product_id,
                    gp.business_id,
                    gp.product_name,
                    gp.main_image,
                    uc.category_name,
                    gp.sub_category,
                    COALESCE(gpv.original_cost, 0),
                    COALESCE(gpv.selling_price, 0),
                    COALESCE(gp.updated_at, gp.created_at)
                FROM Groceries_Products gp
                LEFT JOIN universal_Categories uc ON gp.category_id = uc.category_id
                LEFT JOIN Groceries_ProductVariants_1 gpv ON gp.product_id = gpv.product_id AND COALESCE(gpv.is_active, 1) = 1
            """
            where = " WHERE COALESCE(gp.is_visible, 1) = 1 "
            if include_business_ids:
                where += f" AND gp.business_id IN ({biz_ph}) "
            else:
                where += " AND EXISTS (SELECT 1 FROM businesses b WHERE b.business_id = gp.business_id AND b.businessType = %s) "
                params.append(resolved_type)
            if days is not None:
                where += " AND COALESCE(gp.updated_at, gp.created_at) >= (NOW() - INTERVAL %s DAY) "
                params.append(days)
            order = " ORDER BY COALESCE(gp.updated_at, gp.created_at) DESC, gp.product_id DESC "
            sql_final = sql + where + order + " LIMIT %s OFFSET %s "
            params.extend([limit, offset])
        elif resolved_type == 'R08':
            sql = """
                SELECT
                    fp.product_id,
                    fp.business_id,
                    fp.name,
                    fp.main_image,
                    uc.category_name,
                    fp.subcategory_id,
                    COALESCE(fpv.original_cost, 0),
                    COALESCE(fpv.selling_price, 0),
                    COALESCE(fp.created_at, fp.updated_at, fpv.created_at, fpv.updated_at)
                FROM fashion_products fp
                LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                LEFT JOIN fashion_product_variants fpv ON fpv.product_id = fp.product_id AND COALESCE(fpv.is_active, 1) = 1
                WHERE COALESCE(fp.is_active, 1) = 1
            """
            if include_business_ids:
                sql += f" AND fp.business_id IN ({biz_ph}) "
            else:
                sql += " AND EXISTS (SELECT 1 FROM businesses b WHERE b.business_id = fp.business_id AND b.businessType = %s) "
                params.append(resolved_type)
            if days is not None:
                sql += " AND COALESCE(fp.created_at, fp.updated_at, fpv.created_at, fpv.updated_at) >= (NOW() - INTERVAL %s DAY) "
                params.append(days)
            sql_final = sql + " ORDER BY COALESCE(fp.created_at, fp.updated_at, fpv.created_at, fpv.updated_at) DESC, fp.product_id DESC LIMIT %s OFFSET %s "
            params.extend([limit, offset])
        else:
            return Response({"error": f"Unsupported business type: {resolved_type}. Expected R01, R02, or R08"}, status=status.HTTP_400_BAD_REQUEST)

        with connection.cursor() as cursor:
            cursor.execute(sql_final, params)
            rows = cursor.fetchall()

        items = []
        for r in rows:
            original_cost = float(r[6]) if r[6] is not None else 0.0
            selling_price = float(r[7]) if r[7] is not None else 0.0
            diff_amount = max(0.0, original_cost - selling_price)
            percent_display = 0
            if original_cost and diff_amount > 0:
                try:
                    percent_display = int(round((diff_amount / original_cost) * 100))
                except Exception:
                    percent_display = 0

            created_at = _dt_to_iso(r[8])

            biz_type_for_item = resolved_type
            if resolved_type == 'ALL' and len(r) > 9:
                biz_type_for_item = r[9]

            items.append({
                'item_id': r[0],
                'business_id': r[1],
                'item_name': r[2],
                'item_image': _abs_item_image(request, r[3]),
                'item_category': standardize_category_name(r[4]) if r[4] else None,
                'item_type': r[5],
                'business_type': biz_type_for_item,
                'original_cost': original_cost,
                'selling_price': selling_price,
                'created_at': created_at,
                'diff_amount': f"{diff_amount:.2f}",
                'percent_display': percent_display,
                'discount_percentage': percent_display,
            })

        return Response({
            'success': True,
            'business_type': resolved_type,
            'business_name': display_name,
            'limit': limit,
            'offset': offset,
            'count': len(items),
            'items': items,
        }, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({"success": False, "message": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def on_sale_items(request):
    business_type = (request.query_params.get('business_type') or request.query_params.get('type') or '').strip() or None
    business_id = request.query_params.get('business_id')
    limit = min(_parse_int(request.query_params.get('limit', 20), 20) or 20, 50)
    offset = max(_parse_int(request.query_params.get('offset', 0), 0) or 0, 0)

    if not business_id and not business_type:
        resolved_type = 'ALL'
        display_name = 'All Businesses'
        include_business_ids = None
    else:
        resolved_type, display_name, include_business_ids, err = _resolve_scope(request, business_id, business_type)
        if err:
            return err

    try:
        params = []
        if include_business_ids:
            biz_ph = ','.join(['%s'] * len(include_business_ids))
            params.extend(include_business_ids)

        if resolved_type == 'ALL':
            params = []

            sql_r02 = """
                SELECT
                    m.item_id AS item_id,
                    m.business_id AS business_id,
                    m.item_name AS item_name,
                    m.item_image AS item_image,
                    m.item_category AS item_category,
                    m.item_type AS item_type,
                    COALESCE(m.original_cost, 0) AS original_cost,
                    COALESCE(m.selling_price, 0) AS selling_price,
                    COALESCE(m.updated_at, m.created_at) AS sort_dt,
                    'R02' AS business_type,
                    ((COALESCE(m.original_cost,0) - COALESCE(m.selling_price,0)) / NULLIF(COALESCE(m.original_cost,0),0)) AS discount_ratio
                FROM menuItems m
                WHERE COALESCE(m.status, 1) = 1
                  AND COALESCE(m.is_active, 1) = 1
                  AND COALESCE(m.original_cost, 0) > 0
                  AND COALESCE(m.original_cost, 0) > COALESCE(m.selling_price, 0)
            """

            sql_r01 = """
                SELECT
                    gp.product_id AS item_id,
                    gp.business_id AS business_id,
                    gp.product_name AS item_name,
                    gp.main_image AS item_image,
                    uc.category_name AS item_category,
                    gp.sub_category AS item_type,
                    COALESCE(gpv.original_cost, 0) AS original_cost,
                    COALESCE(gpv.selling_price, 0) AS selling_price,
                    COALESCE(gp.updated_at, gp.created_at) AS sort_dt,
                    'R01' AS business_type,
                    ((COALESCE(gpv.original_cost,0) - COALESCE(gpv.selling_price,0)) / NULLIF(COALESCE(gpv.original_cost,0),0)) AS discount_ratio
                FROM Groceries_Products gp
                LEFT JOIN universal_Categories uc ON gp.category_id = uc.category_id
                JOIN Groceries_ProductVariants_1 gpv ON gp.product_id = gpv.product_id AND COALESCE(gpv.is_active, 1) = 1
                WHERE COALESCE(gp.is_visible, 1) = 1
                  AND COALESCE(gpv.original_cost, 0) > 0
                  AND COALESCE(gpv.original_cost, 0) > COALESCE(gpv.selling_price, 0)
            """

            sql_r08 = """
                SELECT
                    fp.product_id AS item_id,
                    fp.business_id AS business_id,
                    fp.name AS item_name,
                    fp.main_image AS item_image,
                    uc.category_name AS item_category,
                    fp.subcategory_id AS item_type,
                    COALESCE(fpv.original_cost, 0) AS original_cost,
                    COALESCE(fpv.selling_price, 0) AS selling_price,
                    COALESCE(fp.created_at, fp.updated_at, fpv.created_at, fpv.updated_at) AS sort_dt,
                    'R08' AS business_type,
                    ((COALESCE(fpv.original_cost,0) - COALESCE(fpv.selling_price,0)) / NULLIF(COALESCE(fpv.original_cost,0),0)) AS discount_ratio
                FROM fashion_products fp
                LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                JOIN fashion_product_variants fpv ON fpv.product_id = fp.product_id AND COALESCE(fpv.is_active, 1) = 1
                WHERE COALESCE(fp.is_active, 1) = 1
                  AND COALESCE(fpv.original_cost, 0) > 0
                  AND COALESCE(fpv.original_cost, 0) > COALESCE(fpv.selling_price, 0)
            """

            sql = f"""
                SELECT
                    item_id,
                    business_id,
                    item_name,
                    item_image,
                    item_category,
                    item_type,
                    original_cost,
                    selling_price,
                    sort_dt,
                    business_type,
                    discount_ratio
                FROM (
                    {sql_r02}
                    UNION ALL
                    {sql_r01}
                    UNION ALL
                    {sql_r08}
                ) u
                ORDER BY discount_ratio DESC, sort_dt DESC
                LIMIT %s OFFSET %s
            """
            params.extend([limit, offset])

        elif resolved_type == 'R02':
            sql = """
                SELECT
                    m.item_id,
                    m.business_id,
                    m.item_name,
                    m.item_image,
                    m.item_category,
                    m.item_type,
                    COALESCE(m.original_cost, 0),
                    COALESCE(m.selling_price, 0),
                    COALESCE(m.updated_at, m.created_at)
                FROM menuItems m
                WHERE COALESCE(m.status, 1) = 1
                  AND COALESCE(m.is_active, 1) = 1
                  AND COALESCE(m.original_cost, 0) > 0
                  AND COALESCE(m.original_cost, 0) > COALESCE(m.selling_price, 0)
            """
            if include_business_ids:
                sql += f" AND m.business_id IN ({biz_ph}) "
            else:
                sql += " AND EXISTS (SELECT 1 FROM businesses b WHERE b.business_id = m.business_id AND b.businessType = %s) "
                params.append(resolved_type)
            sql += " ORDER BY ((COALESCE(m.original_cost,0) - COALESCE(m.selling_price,0)) / NULLIF(COALESCE(m.original_cost,0),0)) DESC, COALESCE(m.updated_at, m.created_at) DESC "
            sql += " LIMIT %s OFFSET %s "
            params.extend([limit, offset])

        elif resolved_type == 'R01':
            sql = """
                SELECT
                    gp.product_id,
                    gp.business_id,
                    gp.product_name,
                    gp.main_image,
                    uc.category_name,
                    gp.sub_category,
                    COALESCE(gpv.original_cost, 0),
                    COALESCE(gpv.selling_price, 0),
                    COALESCE(gp.updated_at, gp.created_at)
                FROM Groceries_Products gp
                LEFT JOIN universal_Categories uc ON gp.category_id = uc.category_id
                JOIN Groceries_ProductVariants_1 gpv ON gp.product_id = gpv.product_id AND COALESCE(gpv.is_active, 1) = 1
                WHERE COALESCE(gp.is_visible, 1) = 1
                  AND COALESCE(gpv.original_cost, 0) > 0
                  AND COALESCE(gpv.original_cost, 0) > COALESCE(gpv.selling_price, 0)
            """
            if include_business_ids:
                sql += f" AND gp.business_id IN ({biz_ph}) "
            else:
                sql += " AND EXISTS (SELECT 1 FROM businesses b WHERE b.business_id = gp.business_id AND b.businessType = %s) "
                params.append(resolved_type)
            sql += " ORDER BY ((COALESCE(gpv.original_cost,0) - COALESCE(gpv.selling_price,0)) / NULLIF(COALESCE(gpv.original_cost,0),0)) DESC, COALESCE(gp.updated_at, gp.created_at) DESC "
            sql += " LIMIT %s OFFSET %s "
            params.extend([limit, offset])

        elif resolved_type == 'R08':
            sql = """
                SELECT
                    fp.product_id,
                    fp.business_id,
                    fp.name,
                    fp.main_image,
                    uc.category_name,
                    fp.subcategory_id,
                    COALESCE(fpv.original_cost, 0),
                    COALESCE(fpv.selling_price, 0),
                    COALESCE(fp.created_at, fp.updated_at, fpv.created_at, fpv.updated_at)
                FROM fashion_products fp
                LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                JOIN fashion_product_variants fpv ON fpv.product_id = fp.product_id AND COALESCE(fpv.is_active, 1) = 1
                WHERE COALESCE(fp.is_active, 1) = 1
                  AND COALESCE(fpv.original_cost, 0) > 0
                  AND COALESCE(fpv.original_cost, 0) > COALESCE(fpv.selling_price, 0)
            """
            if include_business_ids:
                sql += f" AND fp.business_id IN ({biz_ph}) "
            else:
                sql += " AND EXISTS (SELECT 1 FROM businesses b WHERE b.business_id = fp.business_id AND b.businessType = %s) "
                params.append(resolved_type)
            sql += " ORDER BY ((COALESCE(fpv.original_cost,0) - COALESCE(fpv.selling_price,0)) / NULLIF(COALESCE(fpv.original_cost,0),0)) DESC, COALESCE(fp.created_at, fp.updated_at, fpv.created_at, fpv.updated_at) DESC "
            sql += " LIMIT %s OFFSET %s "
            params.extend([limit, offset])
        else:
            return Response({"error": f"Unsupported business type: {resolved_type}. Expected R01, R02, or R08"}, status=status.HTTP_400_BAD_REQUEST)

        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()

        items = []
        for r in rows:
            original_cost = float(r[6]) if r[6] is not None else 0.0
            selling_price = float(r[7]) if r[7] is not None else 0.0
            diff_amount = max(0.0, original_cost - selling_price)
            percent_display = 0
            if original_cost and diff_amount > 0:
                try:
                    percent_display = int(round((diff_amount / original_cost) * 100))
                except Exception:
                    percent_display = 0

            created_at = _dt_to_iso(r[8])

            biz_type_for_item = resolved_type
            if resolved_type == 'ALL' and len(r) > 9:
                biz_type_for_item = r[9]

            items.append({
                'item_id': r[0],
                'business_id': r[1],
                'item_name': r[2],
                'item_image': _abs_item_image(request, r[3]),
                'item_category': standardize_category_name(r[4]) if r[4] else None,
                'item_type': r[5],
                'business_type': biz_type_for_item,
                'original_cost': original_cost,
                'selling_price': selling_price,
                'created_at': created_at,
                'diff_amount': f"{diff_amount:.2f}",
                'percent_display': percent_display,
                'discount_percentage': percent_display,
                'badge_text': (f"{percent_display}% off" if percent_display > 10 else (f"₹{int(round(diff_amount))} off" if diff_amount > 0 else None)),
            })

        return Response({
            'success': True,
            'business_type': resolved_type,
            'business_name': display_name,
            'limit': limit,
            'offset': offset,
            'count': len(items),
            'items': items,
        }, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({"success": False, "message": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def featured_products(request):
    business_type = (request.query_params.get('business_type') or request.query_params.get('type') or '').strip() or None
    business_id = request.query_params.get('business_id')
    limit = min(_parse_int(request.query_params.get('limit', 20), 20) or 20, 50)
    offset = max(_parse_int(request.query_params.get('offset', 0), 0) or 0, 0)
    min_rating = request.query_params.get('min_rating')
    try:
        min_rating = float(min_rating) if min_rating is not None and str(min_rating).strip() != '' else None
    except Exception:
        min_rating = None

    if not business_id and not business_type:
        resolved_type = 'ALL'
        display_name = 'All Businesses'
        include_business_ids = None
    else:
        resolved_type, display_name, include_business_ids, err = _resolve_scope(request, business_id, business_type)
        if err:
            return err

    try:
        params = []
        if include_business_ids:
            biz_ph = ','.join(['%s'] * len(include_business_ids))
            params.extend(include_business_ids)

        if resolved_type == 'ALL':
            params = []

            sql_r02 = """
                SELECT
                    m.item_id AS item_id,
                    m.business_id AS business_id,
                    m.item_name AS item_name,
                    m.item_image AS item_image,
                    m.item_category AS item_category,
                    m.item_type AS item_type,
                    COALESCE(m.original_cost, 0) AS original_cost,
                    COALESCE(m.selling_price, 0) AS selling_price,
                    COALESCE(m.rating, 4.0) AS rating,
                    COALESCE(m.updated_at, m.created_at) AS sort_dt,
                    'R02' AS business_type
                FROM menuItems m
                WHERE COALESCE(m.status, 1) = 1
                  AND COALESCE(m.is_active, 1) = 1
            """
            if min_rating is not None:
                sql_r02 += " AND COALESCE(m.rating, 0) >= %s "
                params.append(min_rating)

            sql_r01 = """
                SELECT
                    gp.product_id AS item_id,
                    gp.business_id AS business_id,
                    gp.product_name AS item_name,
                    gp.main_image AS item_image,
                    uc.category_name AS item_category,
                    gp.sub_category AS item_type,
                    COALESCE(gpv.original_cost, 0) AS original_cost,
                    COALESCE(gpv.selling_price, 0) AS selling_price,
                    COALESCE(gp.rating, 4.0) AS rating,
                    COALESCE(gp.updated_at, gp.created_at) AS sort_dt,
                    'R01' AS business_type
                FROM Groceries_Products gp
                LEFT JOIN universal_Categories uc ON gp.category_id = uc.category_id
                LEFT JOIN Groceries_ProductVariants_1 gpv ON gp.product_id = gpv.product_id AND COALESCE(gpv.is_active, 1) = 1
                WHERE COALESCE(gp.is_visible, 1) = 1
            """
            if min_rating is not None:
                sql_r01 += " AND COALESCE(gp.rating, 0) >= %s "
                params.append(min_rating)

            sql_r08 = """
                SELECT
                    fp.product_id AS item_id,
                    fp.business_id AS business_id,
                    fp.name AS item_name,
                    fp.main_image AS item_image,
                    uc.category_name AS item_category,
                    fp.subcategory_id AS item_type,
                    COALESCE(fpv.original_cost, 0) AS original_cost,
                    COALESCE(fpv.selling_price, 0) AS selling_price,
                    COALESCE(fp.rating, 4.0) AS rating,
                    COALESCE(fp.created_at, fp.updated_at, fpv.created_at, fpv.updated_at) AS sort_dt,
                    'R08' AS business_type
                FROM fashion_products fp
                LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                LEFT JOIN fashion_product_variants fpv ON fpv.product_id = fp.product_id AND COALESCE(fpv.is_active, 1) = 1
                WHERE COALESCE(fp.is_active, 1) = 1
            """
            if min_rating is not None:
                sql_r08 += " AND COALESCE(fp.rating, 0) >= %s "
                params.append(min_rating)

            sql = f"""
                SELECT
                    item_id,
                    business_id,
                    item_name,
                    item_image,
                    item_category,
                    item_type,
                    original_cost,
                    selling_price,
                    rating,
                    sort_dt,
                    business_type
                FROM (
                    {sql_r02}
                    UNION ALL
                    {sql_r01}
                    UNION ALL
                    {sql_r08}
                ) u
                ORDER BY rating DESC, sort_dt DESC
                LIMIT %s OFFSET %s
            """
            params.extend([limit, offset])

        elif resolved_type == 'R02':
            sql = """
                SELECT
                    m.item_id,
                    m.business_id,
                    m.item_name,
                    m.item_image,
                    m.item_category,
                    m.item_type,
                    COALESCE(m.original_cost, 0),
                    COALESCE(m.selling_price, 0),
                    COALESCE(m.rating, 4.0) as rating,
                    COALESCE(m.updated_at, m.created_at)
                FROM menuItems m
                WHERE COALESCE(m.status, 1) = 1
                  AND COALESCE(m.is_active, 1) = 1
            """
            if include_business_ids:
                sql += f" AND m.business_id IN ({biz_ph}) "
            else:
                sql += " AND EXISTS (SELECT 1 FROM businesses b WHERE b.business_id = m.business_id AND b.businessType = %s) "
                params.append(resolved_type)
            if min_rating is not None:
                sql += " AND COALESCE(m.rating, 0) >= %s "
                params.append(min_rating)
            sql += " ORDER BY COALESCE(m.rating, 0) DESC, COALESCE(m.updated_at, m.created_at) DESC "
            sql += " LIMIT %s OFFSET %s "
            params.extend([limit, offset])

        elif resolved_type == 'R01':
            sql = """
                SELECT
                    gp.product_id,
                    gp.business_id,
                    gp.product_name,
                    gp.main_image,
                    uc.category_name,
                    gp.sub_category,
                    COALESCE(gpv.original_cost, 0),
                    COALESCE(gpv.selling_price, 0),
                    COALESCE(gp.rating, 4.0) as rating,
                    COALESCE(gp.updated_at, gp.created_at)
                FROM Groceries_Products gp
                LEFT JOIN universal_Categories uc ON gp.category_id = uc.category_id
                LEFT JOIN Groceries_ProductVariants_1 gpv ON gp.product_id = gpv.product_id AND COALESCE(gpv.is_active, 1) = 1
                WHERE COALESCE(gp.is_visible, 1) = 1
            """
            if include_business_ids:
                sql += f" AND gp.business_id IN ({biz_ph}) "
            else:
                sql += " AND EXISTS (SELECT 1 FROM businesses b WHERE b.business_id = gp.business_id AND b.businessType = %s) "
                params.append(resolved_type)
            if min_rating is not None:
                sql += " AND COALESCE(gp.rating, 0) >= %s "
                params.append(min_rating)
            sql += " ORDER BY COALESCE(gp.rating, 0) DESC, COALESCE(gp.updated_at, gp.created_at) DESC "
            sql += " LIMIT %s OFFSET %s "
            params.extend([limit, offset])

        elif resolved_type == 'R08':
            sql = """
                SELECT
                    fp.product_id,
                    fp.business_id,
                    fp.name,
                    fp.main_image,
                    uc.category_name,
                    fp.subcategory_id,
                    COALESCE(fpv.original_cost, 0),
                    COALESCE(fpv.selling_price, 0),
                    COALESCE(fp.rating, 4.0) as rating,
                    COALESCE(fp.created_at, fp.updated_at, fpv.created_at, fpv.updated_at)
                FROM fashion_products fp
                LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                LEFT JOIN fashion_product_variants fpv ON fpv.product_id = fp.product_id AND COALESCE(fpv.is_active, 1) = 1
                WHERE COALESCE(fp.is_active, 1) = 1
            """
            if include_business_ids:
                sql += f" AND fp.business_id IN ({biz_ph}) "
            else:
                sql += " AND EXISTS (SELECT 1 FROM businesses b WHERE b.business_id = fp.business_id AND b.businessType = %s) "
                params.append(resolved_type)
            if min_rating is not None:
                sql += " AND COALESCE(fp.rating, 0) >= %s "
                params.append(min_rating)
            sql += " ORDER BY COALESCE(fp.rating, 0) DESC, COALESCE(fp.created_at, fp.updated_at, fpv.created_at, fpv.updated_at) DESC "
            sql += " LIMIT %s OFFSET %s "
            params.extend([limit, offset])
        else:
            return Response({"error": f"Unsupported business type: {resolved_type}. Expected R01, R02, or R08"}, status=status.HTTP_400_BAD_REQUEST)

        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()

        items = []
        for r in rows:
            original_cost = float(r[6]) if r[6] is not None else 0.0
            selling_price = float(r[7]) if r[7] is not None else 0.0
            rating = float(r[8]) if r[8] is not None else 0.0
            diff_amount = max(0.0, original_cost - selling_price)
            percent_display = 0
            if original_cost and diff_amount > 0:
                try:
                    percent_display = int(round((diff_amount / original_cost) * 100))
                except Exception:
                    percent_display = 0

            created_at = _dt_to_iso(r[9])

            items.append({
                'item_id': r[0],
                'business_id': r[1],
                'item_name': r[2],
                'item_image': _abs_item_image(request, r[3]),
                'item_category': standardize_category_name(r[4]) if r[4] else None,
                'item_type': r[5],
                'business_type': (r[10] if (resolved_type == 'ALL' and len(r) > 10) else resolved_type),
                'original_cost': original_cost,
                'selling_price': selling_price,
                'rating': rating,
                'created_at': created_at,
                'diff_amount': f"{diff_amount:.2f}",
                'percent_display': percent_display,
                'discount_percentage': percent_display,
            })

        return Response({
            'success': True,
            'business_type': resolved_type,
            'business_name': display_name,
            'limit': limit,
            'offset': offset,
            'count': len(items),
            'items': items,
        }, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({"success": False, "message": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
def menu_items_by_category(request):
    """
    Fetch items by category with business-type awareness
    URL: POST /consumer/menu-items?category=[value]&business_id=[value]

    Behavior:
    - If business_id is R02 (Restaurant): return menuItems matching category (existing behavior)
    - If business_id is R01 (Grocery): resolve category -> category_id from Groceries_Categories,
      then return products from Groceries_Products for that category (parent + sub-businesses)
    """
    business_id = request.query_params.get("business_id", None)
    category = request.query_params.get("category", None)
    
    if not category:
        return Response({
            "error": "category is required as query parameter"
        }, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        if business_id:
            # Determine business type (include closed businesses for display)
            try:
                business = Business.objects.get(business_id=business_id)
            except Business.DoesNotExist:
                return Response({
                    "error": f"Business with ID {business_id} not found"
                }, status=status.HTTP_404_NOT_FOUND)

            if business.businessType == 'R08':
                with connection.cursor() as cursor:
                    cursor.execute("""
                        SELECT b.business_id
                        FROM businesses b
                        WHERE b.master = %s
                    """, [business_id])
                    sub_rows = cursor.fetchall()

                include_business_ids = [business_id] + [row[0] for row in sub_rows]
                biz_ph = ','.join(['%s'] * len(include_business_ids))

                cat_param = category
                if str(category).strip().isdigit():
                    cat_where = "fp.category_id = %s"
                    try:
                        cat_param = int(str(category).strip())
                    except Exception:
                        cat_param = -1
                else:
                    cat_where = "LOWER(TRIM(uc.category_name)) = LOWER(TRIM(%s))"

                with connection.cursor() as cursor:
                    cursor.execute(f"""
                        SELECT 
                            fpv.variant_id,
                            fpv.business_id,
                            fp.product_id,
                            fp.name,
                            fp.description,
                            fp.main_image,
                            uc.category_name,
                            fp.subcategory_id,
                            fpv.selling_price,
                            fpv.original_cost,
                            COALESCE(fpv.stock, 0) as stock,
                            COALESCE(fpv.stock_qty, 0) as stock_qty,
                            fp.rating,
                            fpv.size,
                            fpv.color,
                            fpv.material,
                            fpv.gender
                        FROM fashion_product_variants fpv
                        JOIN fashion_products fp ON fpv.product_id = fp.product_id
                        LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                        WHERE fpv.is_active = 1
                          AND fp.is_active = 1
                          AND fpv.business_id IN ({biz_ph})
                          AND {cat_where}
                        ORDER BY fp.name ASC, fpv.variant_id ASC
                    """, include_business_ids + [cat_param])
                    rows = cursor.fetchall()

                base_url = f"{request.scheme}://{request.get_host()}"
                items = []
                for r in rows:
                    raw_img = r[5]
                    image_url = None
                    if raw_img:
                        s = str(raw_img)
                        if s.startswith('http://') or s.startswith('https://'):
                            image_url = s
                        else:
                            image_url = f"{base_url}/kirazee/{s.lstrip('/')}"

                    items.append({
                        "variant_id": r[0],
                        "business_id": r[1],
                        "product_id": r[2],
                        "product_name": r[3],
                        "description": r[4],
                        "image_url": image_url,
                        "category": r[6],
                        "subcategory": r[7],
                        "selling_price": str(r[8]) if r[8] is not None else "0.00",
                        "original_cost": str(r[9]) if r[9] is not None else None,
                        "stock": int(r[10]) if r[10] is not None else 0,
                        "stock_qty": int(r[11]) if r[11] is not None else 0,
                        "rating": float(r[12]) if r[12] is not None else None,
                        "size": r[13],
                        "color": r[14],
                        "material": r[15],
                        "gender": r[16],
                    })

                return Response({
                    "success": True,
                    "items": items,
                    "total_items": len(items),
                    "filters": {"business_id": business_id, "category": category},
                    "is_business_open": bool(business.status),
                    "message": f"Found {len(items)} fashion items in category '{category}'"
                }, status=status.HTTP_200_OK)

            if business.businessType == 'R01':
                # Grocery: resolve category -> category_id and fetch from Groceries_Products
                # Collect business_ids to include: parent + sub-businesses (if any)
                with connection.cursor() as cursor:
                    cursor.execute("""
                        SELECT b.business_id
                        FROM businesses b
                        WHERE b.master = %s
                    """, [business_id])
                    sub_rows = cursor.fetchall()

                include_business_ids = [business_id] + [row[0] for row in sub_rows]

                # Find category_id(s) that match the provided category name (case-insensitive, trimmed)
                placeholders = ','.join(['%s'] * len(include_business_ids))
                category_ids = []

                with connection.cursor() as cursor:
                    # Prefer categories actually used by the included businesses
                    cursor.execute(f"""
                        SELECT DISTINCT gc.category_id
                        FROM Groceries_Products gp
                        JOIN Groceries_Categories gc ON gp.category_id = gc.category_id
                        WHERE gp.business_id IN ({placeholders})
                          AND LOWER(TRIM(gc.category_name)) = LOWER(TRIM(%s))
                    """, include_business_ids + [category])
                    category_rows = cursor.fetchall()

                    if not category_rows:
                        # Fallback: global category match (without business scope)
                        cursor.execute("""
                            SELECT gc.category_id
                            FROM Groceries_Categories gc
                            WHERE LOWER(TRIM(gc.category_name)) = LOWER(TRIM(%s))
                            LIMIT 1
                        """, [category])
                        category_rows = cursor.fetchall()

                    category_ids = [row[0] for row in category_rows]

                    if not category_ids:
                        return Response({
                            "success": True,
                            "items": [],
                            "total_items": 0,
                            "filters": {"business_id": business_id, "category": category},
                            "message": f"No products found for category '{category}'"
                        }, status=status.HTTP_200_OK)

                    # Fetch products for the resolved category_ids and included businesses
                    cat_ph = ','.join(['%s'] * len(category_ids))
                    biz_ph = ','.join(['%s'] * len(include_business_ids))

                    cursor.execute(f"""
                        SELECT 
                            gp.product_id,
                            gp.business_id,
                            gp.product_name,
                            gp.brand_name,
                            gp.sub_category,
                            gp.description,
                            gp.main_image,
                            gp.is_organic,
                            gp.rating,
                            gp.created_at,
                            gp.updated_at,
                            COALESCE(gpv.selling_price, 0) as selling_price,
                            gp.is_customizable
                        FROM Groceries_Products gp
                        LEFT JOIN Groceries_ProductVariants_1 gpv ON gp.product_id = gpv.product_id AND gpv.is_active = 1
                        WHERE gp.category_id IN ({cat_ph})
                          AND gp.business_id IN ({biz_ph})
                        ORDER BY gp.product_name
                    """, category_ids + include_business_ids)

                    rows = cursor.fetchall()

                base_url = f"{request.scheme}://{request.get_host()}"
                items = []
                for r in rows:
                    image_url = f"{r[6]}" if r[6] else None
                    items.append({
                        "product_id": r[0],
                        "business_id": r[1],
                        "product_name": r[2],
                        "brand_name": r[3],
                        "sub_category": r[4],
                        "description": r[5],
                        "image_url": image_url,
                        "is_organic": bool(r[7]) if r[7] is not None else False,
                        "rating": float(r[8]) if r[8] is not None else None,
                        "selling_price": str(r[11]) if r[11] is not None else "0.00",
                        "is_customizable": bool(r[12]) if len(r) > 12 and r[12] is not None else False,
                    })

                return Response({
                    "success": True,
                    "items": items,
                    "total_items": len(items),
                    "filters": {"business_id": business_id, "category": category},
                    "is_business_open": bool(business.status),
                    "message": f"Found {len(items)} products in category '{category}'"
                }, status=status.HTTP_200_OK)

            # R02 (Restaurant) or other -> use existing MenuItems flow
            # First, try to get items from the parent business
            query = """
                SELECT * FROM menuItems 
                WHERE business_id = %s AND TRIM(item_category) = TRIM(%s) AND status = 1
                ORDER BY item_name
            """
            menu_items = list(MenuItems.objects.raw(query, [business_id, category]))

            # If no items found in parent business, check sub-level businesses
            if not menu_items:
                query = """
                    SELECT m.* FROM menuItems m
                    JOIN businesses b ON m.business_id = b.business_id
                    WHERE b.master = %s AND TRIM(m.item_category) = TRIM(%s)
                    AND m.status = 1
                    ORDER BY m.item_name
                """
                menu_items = list(MenuItems.objects.raw(query, [business_id, category]))

            serializer = MenuItemsSerializer(menu_items, many=True, context={'request': request})
            return Response({
                "success": True,
                "items": serializer.data,
                "total_items": len(serializer.data),
                "filters": {"business_id": business_id, "category": category},
                "is_business_open": bool(business.status),
                "message": f"Found {len(serializer.data)} menu items in category '{category}'"
            }, status=status.HTTP_200_OK)

        # No business_id provided: keep existing behavior (R02/global)
        query = """
            SELECT * FROM menuItems 
            WHERE TRIM(item_category) = TRIM(%s) AND status = 1
            ORDER BY item_name
        """
        menu_items = list(MenuItems.objects.raw(query, [category]))

        serializer = MenuItemsSerializer(menu_items, many=True, context={'request': request})
        return Response({
            "success": True,
            "items": serializer.data,
            "total_items": len(serializer.data),
            "filters": {"business_id": business_id, "category": category},
            "message": f"Found {len(serializer.data)} menu items in category '{category}'"
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "error": "An error occurred while fetching menu items",
            "details": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
def product_items_by_category(request):
    """
    Fetch product items with category filtering
    URL: POST /consumer/product-items?category=[value]&business_id=[value]
    
    When user mentions category, display the items accordingly
    """
    business_id = request.query_params.get("business_id", None)
    category = request.query_params.get("category", None)
    
    if not category:
        return Response({
            "error": "category is required as query parameter"
        }, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        business = None
        business_type = None
        if business_id:
            business = Business.objects.filter(business_id=business_id).first()
            business_type = getattr(business, 'businessType', None) if business else None

        if business_id and business is None:
            return Response({
                "error": f"Business with ID {business_id} not found"
            }, status=status.HTTP_404_NOT_FOUND)

        if business_type == 'R08':
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT b.business_id
                    FROM businesses b
                    WHERE b.master = %s
                """, [business_id])
                sub_rows = cursor.fetchall()

            include_business_ids = [business_id] + [row[0] for row in sub_rows]
            biz_ph = ','.join(['%s'] * len(include_business_ids))

            cat_param = category
            if str(category).strip().isdigit():
                cat_where = "fp.category_id = %s"
                try:
                    cat_param = int(str(category).strip())
                except Exception:
                    cat_param = -1
            else:
                cat_where = "LOWER(TRIM(uc.category_name)) = LOWER(TRIM(%s))"

            with connection.cursor() as cursor:
                cursor.execute(f"""
                    SELECT 
                        fpv.variant_id,
                        fpv.business_id,
                        fp.product_id,
                        fp.name,
                        fp.description,
                        fp.main_image,
                        uc.category_name,
                        fp.subcategory_id,
                        fpv.selling_price,
                        fpv.original_cost,
                        COALESCE(fpv.stock, 0) as stock,
                        COALESCE(fpv.stock_qty, 0) as stock_qty,
                        fp.rating,
                        fpv.size,
                        fpv.color,
                        fpv.material,
                        fpv.gender
                    FROM fashion_product_variants fpv
                    JOIN fashion_products fp ON fpv.product_id = fp.product_id
                    LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                    WHERE fpv.is_active = 1
                      AND fp.is_active = 1
                      AND fpv.business_id IN ({biz_ph})
                      AND {cat_where}
                    ORDER BY fp.name ASC, fpv.variant_id ASC
                """, include_business_ids + [cat_param])
                rows = cursor.fetchall()

            base_url = f"{request.scheme}://{request.get_host()}"
            items = []
            for r in rows:
                raw_img = r[5]
                image_url = None
                if raw_img:
                    s = str(raw_img)
                    if s.startswith('http://') or s.startswith('https://'):
                        image_url = s
                    else:
                        image_url = f"{base_url}/kirazee/{s.lstrip('/')}"

                items.append({
                    "variant_id": r[0],
                    "business_id": r[1],
                    "product_id": r[2],
                    "product_name": r[3],
                    "description": r[4],
                    "image_url": image_url,
                    "category": r[6],
                    "subcategory": r[7],
                    "selling_price": str(r[8]) if r[8] is not None else "0.00",
                    "original_cost": str(r[9]) if r[9] is not None else None,
                    "stock": int(r[10]) if r[10] is not None else 0,
                    "stock_qty": int(r[11]) if r[11] is not None else 0,
                    "rating": float(r[12]) if r[12] is not None else None,
                    "size": r[13],
                    "color": r[14],
                    "material": r[15],
                    "gender": r[16],
                })

            return Response({
                "success": True,
                "items": items,
                "total_items": len(items),
                "filters": {"business_id": business_id, "category": category},
                "is_business_open": bool(getattr(business, 'status', True)) if business else True,
                "message": f"Found {len(items)} fashion items in category '{category}'"
            }, status=status.HTTP_200_OK)

        if business_id and category:
            # First, try to get items from the parent business
            query = """
                SELECT * FROM GroceryItems 
                WHERE business_id = %s AND item_category = %s AND status = 1
                ORDER BY item_name
            """
            product_items = list(productItems.objects.raw(query, [business_id, category]))
            
            # If no items found in parent business, check sub-level businesses
            if not product_items:
                query = """
                    SELECT g.* FROM GroceryItems g
                    JOIN businesses b ON g.business_id = b.business_id
                    WHERE b.master = %s AND g.item_category = %s 
                    AND g.status = 1 AND b.status = 1
                    ORDER BY g.item_name
                """
                product_items = list(productItems.objects.raw(query, [business_id, category]))
                
        elif category:
            # Filter by category only (all businesses)
            query = """
                SELECT * FROM GroceryItems 
                WHERE item_category = %s AND status = 1
                ORDER BY item_name
            """
            product_items = list(productItems.objects.raw(query, [category]))
        else:
            return Response({
                "error": "Invalid parameters"
            }, status=status.HTTP_400_BAD_REQUEST)

        serializer = productItemsSerializer(product_items, many=True, context={'request': request})
        
        response_data = {
            "success": True,
            "items": serializer.data,
            "total_items": len(serializer.data),
            "filters": {
                "business_id": business_id,
                "category": category
            },
            "message": f"Found {len(serializer.data)} product items in category '{category}'"
        }
        
        return Response(response_data, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            "error": "An error occurred while fetching product items",
            "details": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def item_designs(request):
    """
    List active customizable designs for a grocery product (R01).
    URL: GET /consumer/item-designs/?item_id=<product_id>&business_id=<business_id>

    Returns designs only when the product exists and is marked is_customizable=1.
    """
    product_id = request.query_params.get('item_id')
    business_id = request.query_params.get('business_id')

    if not product_id or not business_id:
        return Response({
            "success": False,
            "error": "item_id and business_id are required as query parameters"
        }, status=status.HTTP_400_BAD_REQUEST)

    try:
        # Verify product exists and is customizable
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT gp.product_id, gp.is_customizable
                FROM Groceries_Products gp
                WHERE gp.product_id = %s AND gp.business_id = %s
                LIMIT 1
                """,
                [product_id, business_id]
            )
            row = cursor.fetchone()

        if not row:
            return Response({
                "success": False,
                "error": "Product not found for the given business_id"
            }, status=status.HTTP_404_NOT_FOUND)

        is_customizable = bool(row[1]) if row[1] is not None else False
        if not is_customizable:
            return Response({
                "success": True,
                "product_id": int(row[0]),
                "is_customizable": False,
                "designs": [],
                "message": "This product is not customizable"
            }, status=status.HTTP_200_OK)

        # Fetch active designs
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT 
                    id, name, design_type, price_delta, asset_url,
                    max_chars, per_char_price, flat_price, base_price,
                    is_active, position
                FROM Groceries_CustomDesigns
                WHERE product_id = %s AND business_id = %s AND is_active = 1
                ORDER BY position ASC, id ASC
                """,
                [product_id, business_id]
            )
            rows = cursor.fetchall()

        designs = []
        for r in rows:
            designs.append({
                "id": int(r[0]),
                "name": r[1],
                "design_type": r[2],
                "price_delta": float(r[3]) if r[3] is not None else 0.0,
                "asset_url": r[4],
                "max_chars": int(r[5]) if r[5] is not None else None,
                "per_char_price": float(r[6]) if r[6] is not None else None,
                "flat_price": float(r[7]) if r[7] is not None else None,
                "base_price": float(r[8]) if r[8] is not None else None,
                "is_active": bool(r[9]) if r[9] is not None else True,
                "position": int(r[10]) if r[10] is not None else 0,
            })

        return Response({
            "success": True,
            "product_id": int(product_id),
            "business_id": str(business_id),
            "is_customizable": True,
            "designs": designs,
            "total": len(designs)
        }, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({
            "success": False,
            "error": str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
