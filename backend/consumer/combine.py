from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from business.models import MenuItems, productItems
from consumer.serializers import BusinessSerializer, MenuItemsSerializer, productItemsSerializer
from rest_framework.pagination import PageNumberPagination
from django.db import connection
from django.db.models import F, ExpressionWrapper, DecimalField
from rest_framework.response import Response
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
import datetime, json, traceback
from .models import MenuCart
from .gro_models import GroceriesCart
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
def calculate_business_rating(business_id):
    """Calculate average rating for a business from its menu items"""
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT AVG(rating) as avg_rating, COUNT(*) as rating_count 
            FROM menuItems 
            WHERE business_id = %s AND rating IS NOT NULL
        """, [business_id])
        result = cursor.fetchone()
        
        if result and result[0]:
            return {
                'ratings': float(result[0]),
                'rating_count': result[1] or 0
            }
    return {
        'ratings': 4.0,  # Default rating if no ratings exist
        'rating_count': 0
    }

#Display Menu Items
@api_view(['GET', 'POST'])
def ItemsViewBasedonBusinessID(request):
    if request.method in ['GET', 'POST']:
        business_id = request.query_params.get("business_id", None)
        business_type = request.query_params.get("type", None)

        if not business_type:
            return Response({"error": "businessType is required"}, status=status.HTTP_400_BAD_REQUEST)

        # Import Business model
        from kirazee_app.models import Business

        try:
            business = None
            if business_id:
                # Get business details with request context (include closed businesses)
                business = Business.objects.get(business_id=business_id)
                business_data = BusinessSerializer(business, context={'request': request}).data
                # Attach open/closed flag for UI
                business_data['is_business_open'] = bool(getattr(business, 'status', True))
                
                # Calculate business rating
                rating_data = calculate_business_rating(business_id)
                business_data.update(rating_data)
            else:
                return Response({"error": "business_id is required"}, status=status.HTTP_400_BAD_REQUEST)

            # Common pagination and filtering setup
            paginator = PageNumberPagination()
            paginator.page_size = 10  # Items per page
            
            # Get query parameters for filtering and ordering
            search = request.query_params.get('search', '')
            category = request.query_params.get('category')
            min_price = request.query_params.get('min_price')
            max_price = request.query_params.get('max_price')
            ordering = request.query_params.get('ordering', 'item_name')
            
            # For Restaurants (R02) → MenuItems 
            if business_type == "R02":
                # Start with base queryset
                items = MenuItems.objects.filter(is_active=True)
                if business_id:
                    items = items.filter(business_id=business_id)
                
                # Apply filters
                if search:
                    items = items.filter(item_name__icontains=search)
                if category:
                    items = items.filter(item_category=category)
                if min_price:
                    items = items.filter(selling_price__gte=min_price)
                if max_price:
                    items = items.filter(selling_price__lte=max_price)
                
                # Apply ordering
                items = items.order_by(ordering)
                
                # Paginate the queryset
                paginated_items = paginator.paginate_queryset(items, request)
                
                # Process items to include ratings with default value and offer metadata
                items_data = []
                for item in paginated_items:
                    item_data = MenuItemsSerializer(item, context={'request': request}).data
                    # Add default rating if not present
                    item_data['rating'] = 4.0  # Default rating
                    item_data['rating_count'] = 0  # Default rating count
                    # Add GST as separate field
                    item_data['gst'] = str(item.gst) if item.gst else "0.00"

                    # Add offer metadata based on original_cost and selling_price
                    try:
                        oc = Decimal(str(item_data.get('original_cost') or '0'))
                        sp = Decimal(str(item_data.get('selling_price') or '0'))
                    except Exception:
                        oc = Decimal('0')
                        sp = Decimal('0')

                    if oc > 0:
                        diff = oc - sp
                        if diff > 0:
                            percent = (diff / oc * Decimal(100))
                            percent_display = int(percent.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                            diff_display = int(diff.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                            if percent > Decimal('10'):
                                badge_text = f"{percent_display}% off"
                                badge_type = 'percent'
                            else:
                                badge_text = f"₹{diff_display} off"
                                badge_type = 'rupee'
                            item_data['diff_amount'] = str(diff.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
                            item_data['percent'] = str(percent.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))
                            item_data['percent_display'] = percent_display
                            item_data['diff_display'] = diff_display
                            item_data['badge_text'] = badge_text
                            item_data['badge_type'] = badge_type
                            item_data['is_featured_offer'] = False
                            # Keep a simple discount percentage for convenience
                            item_data['discount_percentage'] = percent_display
                        else:
                            item_data['diff_amount'] = "0.00"
                            item_data['percent'] = "0.0"
                            item_data['percent_display'] = 0
                            item_data['diff_display'] = 0
                            item_data['badge_text'] = None
                            item_data['badge_type'] = None
                            item_data['is_featured_offer'] = False
                            item_data['discount_percentage'] = 0
                    else:
                        item_data['diff_amount'] = "0.00"
                        item_data['percent'] = "0.0"
                        item_data['percent_display'] = 0
                        item_data['diff_display'] = 0
                        item_data['badge_text'] = None
                        item_data['badge_type'] = None
                        item_data['is_featured_offer'] = False
                        item_data['discount_percentage'] = 0

                    items_data.append(item_data)
                
                LIMIT_OFFERS = 6
                offer_qs = (
                    MenuItems.objects.filter(
                        is_active=True,
                        status=True,
                        business_id=business_id,
                        original_cost__isnull=False,
                        selling_price__isnull=False,
                        original_cost__gt=0,
                    )
                    .annotate(
                        diff_amount=ExpressionWrapper(
                            F('original_cost') - F('selling_price'),
                            output_field=DecimalField(max_digits=10, decimal_places=2),
                        )
                    )
                    .filter(diff_amount__gt=0)
                )
                candidates = list(
                    offer_qs.values(
                        'item_id', 'item_name', 'description', 'item_image', 'item_category',
                        'item_type', 'selling_price', 'original_cost', 'gst', 'charges', 'quantity'
                    )[:200]
                )
                processed = []
                for it in candidates:
                    try:
                        oc = Decimal(str(it.get('original_cost') or '0'))
                        sp = Decimal(str(it.get('selling_price') or '0'))
                    except InvalidOperation:
                        continue
                    if oc <= 0:
                        continue
                    diff = oc - sp
                    if diff <= 0:
                        continue
                    percent = (diff / oc * Decimal(100))
                    percent_display = int(percent.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                    diff_display = int(diff.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                    if percent > Decimal('10'):
                        badge_text = f"{percent_display}% off"
                        badge_type = 'percent'
                    else:
                        badge_text = f"₹{diff_display} off"
                        badge_type = 'rupee'
                    raw_image = it.get('item_image')
                    image_url = None
                    if raw_image:
                        s = str(raw_image)
                        if s.startswith('http://') or s.startswith('https://'):
                            image_url = s
                        else:
                            image_url = request.build_absolute_uri(f'/kirazee/{s}')
                    processed.append({
                        'item_id': it.get('item_id'),
                        'item_name': it.get('item_name'),
                        'item_image': image_url,
                        'selling_price': str(sp),
                        'original_cost': str(oc),
                        'diff_amount': str(diff.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)),
                        'percent': str(percent.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)),
                        'percent_display': percent_display,
                        'diff_display': diff_display,
                        'badge_text': badge_text,
                        'badge_type': badge_type,
                        'is_featured_offer': False,
                    })
                processed.sort(key=lambda x: (-float(x['percent']), float(x['selling_price']) if x['selling_price'] else 0))
                top_offers = processed[:LIMIT_OFFERS]
                
                # Return paginated response
                return paginator.get_paginated_response({
                    'business': business_data,
                    'is_business_open': bool(getattr(business, 'status', True)),
                    'top_offers': top_offers,
                    'items': items_data,
                    'total_items': items.count(),
                    'total_pages': paginator.page.paginator.num_pages,
                    'current_page': paginator.page.number,
                    'page_size': paginator.page_size
                })

            # For Groceries_Products Table (R01) → Groceries_Products table (using raw SQL for consistency)
            elif business_type == "R01":
                try:
                    include_business_ids = [business_id]
                    with connection.cursor() as cursor:
                        cursor.execute("""
                            SELECT b.business_id
                            FROM businesses b
                            WHERE b.master = %s
                        """, [business_id])
                        sub_rows = cursor.fetchall()
                    include_business_ids.extend([r[0] for r in sub_rows if r and r[0]])
                    biz_placeholders = ','.join(['%s'] * len(include_business_ids))

                    # Build base query with filters
                    base_query = """
                        SELECT 
                            gp.product_id as item_id,
                            gp.product_name as item_name,
                            gp.description,
                            gp.main_image as item_image,
                            COALESCE(uc_sub.category_id, uc_by_id.category_id) as category_id,
                            COALESCE(NULLIF(TRIM(gp.sub_category), ''), uc_by_id.category_name, uc_sub.category_name) as item_category,
                            COALESCE(uc_sub.parent_category_id, uc_by_id.parent_category_id) as parent_category_id,
                            uc_parent.category_name as parent_category_name,
                            gp.sub_category as item_type,
                            COALESCE(gpv.selling_price, 0) as selling_price,
                            COALESCE(gpv.original_cost, 0) as original_cost,
                            0 as gst,
                            COALESCE(gpv.charges, 0) as charges,
                            COALESCE(gpv.stock, 0) as stock,
                            COALESCE(gpv.is_active, 1) as is_active,
                            COALESCE(gpv.is_active, 1) as status,
                            gp.rating,
                            gp.created_at,
                            gp.item_placed_at,
                            gp.is_customizable,
                            COALESCE(uc_sub.category_id, uc_by_id.category_id) as sub_category_id,
                            COALESCE(NULLIF(TRIM(gp.sub_category), ''), uc_by_id.category_name, uc_sub.category_name) as sub_category_name
                        FROM Groceries_Products gp
                        LEFT JOIN businesses b0 ON b0.business_id = gp.business_id
                        LEFT JOIN universal_Categories uc_by_id
                            ON uc_by_id.category_id = gp.category_id
                            AND EXISTS (
                                SELECT 1
                                FROM category_mapping cm
                                WHERE cm.is_active = 1
                                  AND cm.category_id = uc_by_id.category_id
                                  AND (cm.business_id = gp.business_id OR cm.business_id = b0.master)
                            )
                        LEFT JOIN universal_Categories uc_sub
                            ON gp.sub_category IS NOT NULL
                            AND TRIM(gp.sub_category) != ''
                            AND LOWER(
                                REPLACE(REPLACE(REPLACE(REPLACE(TRIM(uc_sub.category_name), '&', ''), ' ', ''), '-', ''), '_', '')
                            ) = LOWER(
                                REPLACE(REPLACE(REPLACE(REPLACE(TRIM(gp.sub_category), '&', ''), ' ', ''), '-', ''), '_', '')
                            )
                            AND EXISTS (
                                SELECT 1
                                FROM category_mapping cm
                                WHERE cm.is_active = 1
                                  AND cm.category_id = uc_sub.category_id
                                  AND (cm.business_id = gp.business_id OR cm.business_id = b0.master)
                            )
                        LEFT JOIN universal_Categories uc_parent ON uc_parent.category_id = COALESCE(uc_sub.parent_category_id, uc_by_id.parent_category_id)
                        LEFT JOIN Groceries_ProductVariants_1 gpv ON gp.product_id = gpv.product_id
                        WHERE 1=1
                    """
                    params = []
                    
                    base_query += " AND COALESCE(gp.is_visible, 1) = 1"
                    # Add business_id filter
                    if business_id:
                        base_query += f" AND gp.business_id IN ({biz_placeholders})"
                        params.extend(include_business_ids)
                    
                    # Apply search filter
                    if search:
                        base_query += " AND gp.product_name LIKE %s"
                        params.append(f"%{search}%")
                    
                    # Apply category filter
                    if category:
                        mapped_category_ids = set()
                        with connection.cursor() as cursor:
                            cursor.execute(f"""
                                SELECT DISTINCT cm.category_id
                                FROM category_mapping cm
                                WHERE cm.business_id IN ({biz_placeholders})
                                AND cm.is_active = 1
                            """, include_business_ids)
                            mapped_category_ids = set([int(r[0]) for r in cursor.fetchall() if r and r[0] is not None])

                        resolved_id = None
                        resolved_name = None
                        resolved_parent_id = None
                        with connection.cursor() as cursor:
                            if str(category).strip().isdigit():
                                resolved_id = int(str(category).strip())
                                cursor.execute("""
                                    SELECT uc.category_id, TRIM(uc.category_name) as category_name, uc.parent_category_id
                                    FROM universal_Categories uc
                                    WHERE uc.category_id = %s
                                    LIMIT 1
                                """, [resolved_id])
                            else:
                                cursor.execute("""
                                    SELECT uc.category_id, TRIM(uc.category_name) as category_name, uc.parent_category_id
                                    FROM universal_Categories uc
                                    WHERE LOWER(TRIM(uc.category_name)) = LOWER(TRIM(%s))
                                    LIMIT 1
                                """, [category])

                            row = cursor.fetchone()
                            if row and row[0] is not None:
                                resolved_id = int(row[0])
                                resolved_name = row[1]
                                resolved_parent_id = row[2]

                        if resolved_id is None or not mapped_category_ids:
                            base_query += " AND 1=0"
                        else:
                            if resolved_parent_id not in (None, ''):
                                # Child category selected (e.g., Oral Care). Products may be stored as:
                                # - gp.category_id = child_id
                                # - OR gp.category_id = parent_id AND gp.sub_category = child_name
                                if resolved_id not in mapped_category_ids:
                                    base_query += " AND 1=0"
                                else:
                                    try:
                                        parent_id_int = int(resolved_parent_id)
                                    except Exception:
                                        parent_id_int = None

                                    if parent_id_int is None:
                                        base_query += " AND gp.category_id = %s"
                                        params.append(resolved_id)
                                    else:
                                        base_query += " AND (gp.category_id = %s OR (gp.category_id = %s AND LOWER(TRIM(gp.sub_category)) = LOWER(TRIM(%s))))"
                                        params.extend([resolved_id, parent_id_int, resolved_name or str(category)])
                            else:
                                # Parent category selected. Include any mapped descendants.
                                all_ids = set([resolved_id])
                                frontier = set([resolved_id])
                                while frontier:
                                    ph = ','.join(['%s'] * len(frontier))
                                    with connection.cursor() as cursor:
                                        cursor.execute(f"""
                                            SELECT uc.category_id
                                            FROM universal_Categories uc
                                            WHERE uc.parent_category_id IN ({ph})
                                        """, list(frontier))
                                        child_ids = set([int(r[0]) for r in cursor.fetchall() if r and r[0] is not None])
                                    new_ids = child_ids - all_ids
                                    all_ids |= new_ids
                                    frontier = new_ids

                                mapped_subtree_ids = sorted(list(all_ids.intersection(mapped_category_ids)))
                                if not mapped_subtree_ids:
                                    base_query += " AND 1=0"
                                else:
                                    cat_ph = ','.join(['%s'] * len(mapped_subtree_ids))
                                    base_query += f" AND (gp.category_id IN ({cat_ph})"
                                    params.extend(mapped_subtree_ids)

                                    mapped_child_ids = [cid for cid in mapped_subtree_ids if cid != resolved_id]
                                    if mapped_child_ids:
                                        names_ph = ','.join(['%s'] * len(mapped_child_ids))
                                        with connection.cursor() as cursor:
                                            cursor.execute(f"""
                                                SELECT TRIM(uc.category_name) as category_name
                                                FROM universal_Categories uc
                                                WHERE uc.category_id IN ({names_ph})
                                            """, mapped_child_ids)
                                            mapped_child_names = [r[0] for r in cursor.fetchall() if r and r[0]]

                                        mapped_child_names = [n for n in mapped_child_names if n]
                                        if mapped_child_names:
                                            sub_ph = ','.join(['%s'] * len(mapped_child_names))
                                            base_query += f" OR (gp.category_id = %s AND LOWER(TRIM(gp.sub_category)) IN ({sub_ph}))"
                                            params.append(resolved_id)
                                            params.extend(mapped_child_names)

                                    base_query += ")"
                    
                    # Apply price filters
                    if min_price or max_price:
                        return Response({"error": "Price filtering not supported for grocery products"}, status=status.HTTP_400_BAD_REQUEST)
                    
                    # Apply ordering
                    ordering_map = {
                        'product_name': 'item_name',
                        'selling_price': 'selling_price',
                        'created_at': 'created_at'
                    }
                    order_field = ordering_map.get(ordering.lstrip('-'), 'item_name')
                    if ordering.startswith('-'):
                        base_query += f" ORDER BY {order_field} DESC"
                    else:
                        base_query += f" ORDER BY {order_field} ASC"
                    
                    # Execute query to get items
                    with connection.cursor() as cursor:
                        cursor.execute(base_query, params)
                        rows = cursor.fetchall()
                    
                    LIMIT_OFFERS = 6
                    top_candidates = []
                    for row in rows:
                        try:
                            oc = Decimal(str(row[10] or '0'))
                            sp = Decimal(str(row[9] or '0'))
                        except InvalidOperation:
                            continue
                        if oc <= 0:
                            continue
                        diff = oc - sp
                        if diff <= 0:
                            continue
                        percent = (diff / oc * Decimal(100))
                        percent_display = int(percent.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                        diff_display = int(diff.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                        if percent > Decimal('10'):
                            badge_text = f"{percent_display}% off"
                            badge_type = 'percent'
                        else:
                            badge_text = f"₹{diff_display} off"
                            badge_type = 'rupee'
                        final_url = None
                        item_image = row[3]
                        if item_image:
                            raw_path = str(item_image or '').strip()
                            if raw_path.startswith('http://') or raw_path.startswith('https://'):
                                final_url = raw_path
                            else:
                                raw_path = raw_path.replace('/kirazee/media/media/', '/kirazee/media/')
                                raw_path = raw_path.replace('/media/media/', '/media/')
                                if raw_path.startswith('/kirazee/'):
                                    final_url = request.build_absolute_uri(raw_path)
                                elif raw_path.startswith('/media/'):
                                    final_url = request.build_absolute_uri(f'/kirazee{raw_path}')
                                elif raw_path.startswith('media/'):
                                    final_url = request.build_absolute_uri(f'/kirazee/{raw_path}')
                                else:
                                    final_url = request.build_absolute_uri(f'/kirazee/media/{raw_path.lstrip("/")}')
                        top_candidates.append({
                            'item_id': row[0],
                            'item_name': row[1],
                            'item_image': final_url,
                            'selling_price': str(sp),
                            'original_cost': str(oc),
                            'diff_amount': str(diff.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)),
                            'percent': str(percent.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)),
                            'percent_display': percent_display,
                            'diff_display': diff_display,
                            'badge_text': badge_text,
                            'badge_type': badge_type,
                            'is_featured_offer': False,
                            # Parent category metadata for offers as well
                            'category_id': row[4],
                            'item_category': row[5],
                            'parent_category_id': row[6],
                            'parent_category_name': row[7],
                            'sub_category_id': row[20] if len(row) > 20 else row[4],
                            'sub_category_name': row[21] if len(row) > 21 else row[5],
                            # Add missing GST and charges fields
                            'gst': str(row[11]) if row[11] else "0",
                            'charges': float(row[12]) if row[12] else 0,
                        })
                    top_candidates.sort(key=lambda x: (-float(x['percent']), float(x['selling_price']) if x['selling_price'] else 0))
                    top_offers = top_candidates[:LIMIT_OFFERS]
                    
                    # Convert to list of dictionaries for pagination
                    items_data = []
                    for row in rows:
                        item_dict = {
                            'item_id': row[0],
                            'item_name': row[1],
                            'description': row[2],
                            'item_image': row[3],
                            'category_id': row[4],
                            'item_category': row[5],
                            'parent_category_id': row[6],
                            'parent_category_name': row[7],
                            'sub_category_id': row[20] if len(row) > 20 else row[4],
                            'selling_price': float(row[9]) if row[9] else 0,
                            'original_cost': float(row[10]) if row[10] is not None else None,
                            'gst': str(row[11]) if row[11] else "0",
                            'charges': float(row[12]) if row[12] else 0,
                            'stock': row[13] or 0,
                            'is_active': bool(row[14]),
                            'status': bool(row[15]),
                            'rating': float(row[16]) if row[16] else 4.0,
                            'item_placed_at': row[18],
                            'is_customizable': bool(row[19]) if len(row) > 19 and row[19] is not None else False,
                            'rating_count': 0
                        }
                        
                        # Process item_image for R01 - remove base URL if present
                        if item_dict['item_image']:
                            item_image = item_dict['item_image']
                            # If it contains a full URL, extract just the media path
                            if 'http' in item_image:
                                # Find the media path
                                media_index = item_image.find('/media/')
                                if media_index != -1:
                                    item_dict['item_image'] = item_image[media_index:]
                                else:
                                    # Fallback: find /kirazee/media/
                                    kirazee_media_index = item_image.find('/kirazee/media')
                                    if kirazee_media_index != -1:
                                        item_dict['item_image'] = item_image[kirazee_media_index + 8:]  # Remove /kirazee
                        else:
                            item_dict['item_image'] = None
                        items_data.append(item_dict)
                    
                    # Paginate the results
                    paginator = PageNumberPagination()
                    paginator.page_size = 10
                    
                    # Set the page number
                    page = request.query_params.get('page', 1)
                    try:
                        page = int(page)
                        if page < 1:
                            page = 1
                    except (ValueError, TypeError):
                        page = 1
                    
                    # Manual pagination
                    start_index = (page - 1) * paginator.page_size
                    end_index = start_index + paginator.page_size
                    paginated_items = items_data[start_index:end_index]
                    
                    # Add image URLs, ratings and offer metadata
                    for item in paginated_items:
                        # Add image URL
                        if item.get('item_image'):
                            raw_path = str(item.get('item_image') or '').strip()
                            # If already absolute, keep as-is
                            if raw_path.startswith('http://') or raw_path.startswith('https://'):
                                final_url = raw_path
                            else:
                                # Normalize duplicate media segments
                                raw_path = raw_path.replace('/kirazee/media/media/', '/kirazee/media/')
                                raw_path = raw_path.replace('/media/media/', '/media/')
                                if raw_path.startswith('/kirazee/'):
                                    final_url = request.build_absolute_uri(raw_path)
                                elif raw_path.startswith('/media/'):
                                    final_url = request.build_absolute_uri(f'/kirazee{raw_path}')
                                elif raw_path.startswith('media/'):
                                    final_url = request.build_absolute_uri(f'/kirazee/{raw_path}')
                                else:
                                    # Treat as relative under media root
                                    final_url = request.build_absolute_uri(f'/kirazee/media/{raw_path.lstrip("/")}')
                            item['item_image'] = final_url
                        else:
                            item['item_image'] = None

                        # Add offer metadata based on original_cost and selling_price
                        try:
                            oc = Decimal(str(item.get('original_cost') if item.get('original_cost') is not None else '0'))
                            sp = Decimal(str(item.get('selling_price') if item.get('selling_price') is not None else '0'))
                        except Exception:
                            oc = Decimal('0')
                            sp = Decimal('0')

                        if oc > 0:
                            diff = oc - sp
                            if diff > 0:
                                percent = (diff / oc * Decimal(100))
                                percent_display = int(percent.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                                diff_display = int(diff.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                                if percent > Decimal('10'):
                                    badge_text = f"{percent_display}% off"
                                    badge_type = 'percent'
                                else:
                                    badge_text = f"₹{diff_display} off"
                                    badge_type = 'rupee'
                                item['diff_amount'] = str(diff.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
                                item['percent'] = str(percent.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))
                                item['percent_display'] = percent_display
                                item['diff_display'] = diff_display
                                item['badge_text'] = badge_text
                                item['badge_type'] = badge_type
                                item['is_featured_offer'] = False
                                item['discount_percentage'] = percent_display
                            else:
                                item['diff_amount'] = "0.00"
                                item['percent'] = "0.0"
                                item['percent_display'] = 0
                                item['diff_display'] = 0
                                item['badge_text'] = None
                                item['badge_type'] = None
                                item['is_featured_offer'] = False
                                item['discount_percentage'] = 0
                        else:
                            item['diff_amount'] = "0.00"
                            item['percent'] = "0.0"
                            item['percent_display'] = 0
                            item['diff_display'] = 0
                            item['badge_text'] = None
                            item['badge_type'] = None
                            item['is_featured_offer'] = False
                            item['discount_percentage'] = 0
                    
                    # Calculate pagination metadata
                    total_items = len(items_data)
                    total_pages = (total_items + paginator.page_size - 1) // paginator.page_size
                    
                    # Return paginated response
                    response_data = {
                        'business': business_data,
                        'is_business_open': bool(getattr(business, 'status', True)),
                        'top_offers': top_offers,
                        'items': paginated_items,
                        'total_items': total_items,
                        'total_pages': total_pages,
                        'current_page': page,
                        'page_size': paginator.page_size,
                        'next': page + 1 if page < total_pages else None,
                        'previous': page - 1 if page > 1 else None
                    }
                    return Response(response_data, status=status.HTTP_200_OK)
                    
                except Exception as e:
                    error_trace = traceback.format_exc()
                    error_response = {
                        "error": "An error occurred while processing your request",
                        "details": str(e)
                    }
                    if settings.DEBUG:
                        error_response["trace"] = error_trace
                    return Response(error_response, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            # For Fashion Products (R08) → fashion_products table with variants
            elif business_type == "R08":
                try:
                    from django.db.models import Prefetch
                    from business.models import FashionProduct, FashionProductVariant
                    from business.serializers import FashionProductSerializer, FashionProductVariantSerializer, FashionProductWithVariantsSerializer

                    # Start with base queryset
                    items = FashionProduct.objects.filter(is_active=True)
                    if business_id:
                        items = items.filter(business_id=business_id)

                    # Apply filters
                    if search:
                        items = items.filter(name__icontains=search)
                    if category:
                        items = items.filter(category__category_name=category)
                    if min_price:
                        items = items.filter(base_price__gte=min_price)
                    if max_price:
                        items = items.filter(base_price__lte=max_price)

                    # Apply ordering
                    # Map common ordering names to actual model fields for R08
                    order_map = {
                        'item_name': 'name',
                        'selling_price': 'base_price',
                    }
                    order_field = order_map.get(ordering.lstrip('-'), ordering.lstrip('-'))
                    order_prefix = '-' if ordering.startswith('-') else ''
                    items = items.order_by(f'{order_prefix}{order_field}')

                    # Prefetch variants for performance
                    items = items.prefetch_related(
                        Prefetch('variants', queryset=FashionProductVariant.objects.filter(is_active=True))
                    )

                    # Paginate the queryset
                    paginated_items = paginator.paginate_queryset(items, request)

                    # Serialize items with variants
                    items_data = []
                    for item in paginated_items:
                        item_data = FashionProductWithVariantsSerializer(item, context={'request': request}).data
                        # Resolve subcategory name if stored as ID
                        if isinstance(item_data.get('subcategory'), (int, str)) and str(item_data['subcategory']).isdigit():
                            with connection.cursor() as cur:
                                cur.execute("SELECT category_name FROM universal_Categories WHERE category_id = %s", [int(item_data['subcategory'])])
                                row = cur.fetchone()
                                if row:
                                    item_data['subcategory'] = row[0]
                        # Add default rating if not present
                        item_data['rating'] = 4.0
                        item_data['rating_count'] = 0
                        # Add GST as separate field
                        item_data['gst'] = str(item_data.get('gst_rate_default', '0.00'))

                        # Add offer metadata based on original_cost and selling_price (use first variant)
                        variants = item_data.get('variants', [])
                        if variants:
                            first_variant = variants[0]
                            try:
                                oc = Decimal(str(first_variant.get('original_cost') or '0'))
                                sp = Decimal(str(first_variant.get('selling_price') or '0'))
                            except Exception:
                                oc = Decimal('0')
                                sp = Decimal('0')

                            if oc > 0:
                                diff = oc - sp
                                if diff > 0:
                                    percent = (diff / oc * Decimal(100))
                                    percent_display = int(percent.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                                    diff_display = int(diff.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                                    if percent > Decimal('10'):
                                        badge_text = f"{percent_display}% off"
                                        badge_type = 'percent'
                                    else:
                                        badge_text = f"₹{diff_display} off"
                                        badge_type = 'rupee'
                                    item_data['diff_amount'] = str(diff.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
                                    item_data['percent'] = str(percent.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))
                                    item_data['percent_display'] = percent_display
                                    item_data['diff_display'] = diff_display
                                    item_data['badge_text'] = badge_text
                                    item_data['badge_type'] = badge_type
                                    item_data['is_featured_offer'] = False
                                    item_data['discount_percentage'] = percent_display
                                else:
                                    item_data['diff_amount'] = "0.00"
                                    item_data['percent'] = "0.0"
                                    item_data['percent_display'] = 0
                                    item_data['diff_display'] = 0
                                    item_data['badge_text'] = None
                                    item_data['badge_type'] = None
                                    item_data['is_featured_offer'] = False
                                    item_data['discount_percentage'] = 0
                            else:
                                item_data['diff_amount'] = "0.00"
                                item_data['percent'] = "0.0"
                                item_data['percent_display'] = 0
                                item_data['diff_display'] = 0
                                item_data['badge_text'] = None
                                item_data['badge_type'] = None
                                item_data['is_featured_offer'] = False
                                item_data['discount_percentage'] = 0
                        else:
                            item_data['diff_amount'] = "0.00"
                            item_data['percent'] = "0.0"
                            item_data['percent_display'] = 0
                            item_data['diff_display'] = 0
                            item_data['badge_text'] = None
                            item_data['badge_type'] = None
                            item_data['is_featured_offer'] = False
                            item_data['discount_percentage'] = 0

                        items_data.append(item_data)

                    # Return paginated response
                    return paginator.get_paginated_response({
                        'business': business_data,
                        'is_business_open': bool(getattr(business, 'status', True)),
                        'top_offers': [],  # No top offers for fashion yet
                        'items': items_data,
                        'total_items': items.count(),
                        'total_pages': paginator.page.paginator.num_pages,
                        'current_page': paginator.page.number,
                        'page_size': paginator.page_size
                    })

                except Exception as e:
                    error_trace = traceback.format_exc()
                    error_response = {
                        "error": "An error occurred while processing your request",
                        "details": str(e)
                    }
                    if settings.DEBUG:
                        error_response["trace"] = error_trace
                    return Response(error_response, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            else:
                return Response({"error": "Invalid businessType"}, status=status.HTTP_400_BAD_REQUEST)

        except Business.DoesNotExist:
            return Response({"error": "Business not found"}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

#Add to Cart
@api_view(['POST'])
def AddToCartViewBasedonBusinessID(request):
    user_id = request.GET.get("user_id")
    business_id = request.GET.get("business_id")
    item_id = request.data.get("item_id")
    quantity = int(request.data.get("quantity", 1))
    customizations_input = request.data.get("customizations")

    if getattr(settings, 'DEBUG', False):
        print("[AddToCart] incoming", {
            "user_id": user_id,
            "business_id": business_id,
            "item_id": item_id,
            "quantity": quantity,
            "customizations_type": type(customizations_input).__name__,
            "customizations": customizations_input,
        })

    try:
        if isinstance(customizations_input, str):
            customizations_obj = json.loads(customizations_input)
        else:
            customizations_obj = customizations_input
    except Exception:
        customizations_obj = None

    if getattr(settings, 'DEBUG', False):
        print("[AddToCart] parsed customizations", {
            "customizations_obj_type": type(customizations_obj).__name__,
            "customizations_obj": customizations_obj,
        })

    customizations_db = json.dumps(customizations_obj) if customizations_obj is not None else None

    if not user_id or not business_id:
        return JsonResponse({"error": "user_id and business_id are required in URL params"}, status=400)

    try:
        user_id = int(user_id)
        item_id = int(item_id)
    except (ValueError, TypeError) as e:
        return JsonResponse({"error": "Invalid ID format", "details": str(e)}, status=400)

    # 1. Get business type
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT businessType FROM businesses WHERE business_id=%s", [business_id])
            row = cursor.fetchone()
    except Exception as e:
        print("[AddToCart] ERROR at fetch businessType:", str(e))
        print(traceback.format_exc())
        return JsonResponse({"error": "Internal server error", "stage": "fetch_business_type", "details": str(e)}, status=500)

    if not row:
        return JsonResponse({"error": "Business not found"}, status=404)

    business_type = row[0]

    # ---------------- CASE R02 (Restaurants) ---------------- #
    if business_type == "R02":
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT item_id, item_name, description, selling_price, availability_timings
                FROM menuItems
                WHERE item_id=%s AND business_id=%s AND is_active=1 AND status=1
                """,
                [item_id, business_id],
            )
            menu_item = cursor.fetchone()

        if not menu_item:
            return JsonResponse({"error": "Menu item not found or inactive"}, status=404)

        # Handle potential NULL values safely and ensure correct types
        db_item_id, item_name, description, selling_price, availability_timings = menu_item
        item_id = int(db_item_id)  # Ensure item_id is integer from database result

        # Availability check
        today = datetime.datetime.now().strftime("%a").lower()[:3]
        current_time = datetime.datetime.now().strftime("%H:%M")

        # Parse availability_timings from JSON string if it's a string
        try:
            if isinstance(availability_timings, str):
                availability = json.loads(availability_timings or '{}')
            else:
                availability = availability_timings or {}
                
            available_today = availability.get(today, [])
            is_available = any(
                slot["open"] <= current_time <= slot["close"] 
                for slot in available_today
            ) if available_today else True  # If no timings set, assume always available
            
        except (json.JSONDecodeError, TypeError):
            # If JSON parsing fails, assume item is always available
            is_available = True

        if not is_available:
            return JsonResponse({"error": "Item is not available at this moment"}, status=400)

        # Insert/Update menuCart
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, quantity FROM menuCart WHERE user_id=%s AND business_id=%s AND menu_id=%s",
                [user_id, business_id, item_id],
            )
            row = cursor.fetchone()

            if row:
                cart_id, existing_qty = row
                new_qty = existing_qty + quantity
                if customizations_db is not None:
                    cursor.execute("UPDATE menuCart SET quantity=%s, customizations=%s, updated_at=NOW() WHERE id=%s", [new_qty, customizations_db, cart_id])
                else:
                    cursor.execute("UPDATE menuCart SET quantity=%s, updated_at=NOW() WHERE id=%s", [new_qty, cart_id])
                message = "Menu Cart increased with quantity"
            else:
                cursor.execute("SELECT COALESCE(MAX(id), 1100) + 1 FROM menuCart")
                new_id = cursor.fetchone()[0]
                cursor.execute(
                    """
                    INSERT INTO menuCart (id, user_id, menu_id, quantity, business_id, customizations, added_at, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, NOW(), NOW())
                    """,
                    [new_id, user_id, item_id, quantity, business_id, customizations_db if customizations_db is not None else json.dumps([])],
                )
                new_qty = quantity
                message = "Menu added to cart successfully"

        item_details = {
            "item_id": item_id,
            "item_name": item_name,
            "description": description,
            "selling_price": str(selling_price),
            "quantity": new_qty,
            "customizations": customizations_obj if customizations_obj is not None else []
        }

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT c.id, c.menu_id, c.quantity, m.item_name, m.description, m.selling_price, c.customizations
                FROM menuCart c
                JOIN menuItems m ON c.menu_id = m.item_id
                WHERE c.user_id=%s AND c.business_id=%s
                """,
                [user_id, business_id],
            )
            cart_rows = cursor.fetchall()

        menu_details = [
            {
                "cart_id": r[0],
                "item_id": r[1],
                "quantity": r[2],
                "item_name": r[3],
                "description": r[4],
                "selling_price": str(r[5]),
                "customizations": (
                    json.loads(r[6].decode('utf-8')) if isinstance(r[6], (bytes, bytearray)) else
                    (json.loads(r[6]) if isinstance(r[6], str) else (r[6] or []))
                )
            }
            for r in cart_rows
        ]

        return JsonResponse({"message": message, "item_details": item_details, "menu_details": menu_details}, status=200)

    # ---------------- CASE R01 (Groceries) ---------------- #
    elif business_type == "R01":
        # First, try to find by product_id (since we now use product_id consistently)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT 
                        gpv.variant_id, gp.product_name, gp.description, gpv.selling_price, gpv.stock, gpv.is_active, gp.product_id
                    FROM Groceries_ProductVariants_1 gpv
                    JOIN Groceries_Products gp ON gpv.product_id = gp.product_id
                    WHERE gp.product_id=%s AND gp.business_id=%s AND gpv.is_active=1
                    ORDER BY gpv.variant_id ASC
                    LIMIT 1
                    """,
                    [item_id, business_id],
                )
                grocery_item = cursor.fetchone()
        except Exception as e:
            print("[AddToCart] ERROR at R01 fetch by product_id:", str(e))
            print(traceback.format_exc())
            return JsonResponse({"error": "Internal server error", "stage": "r01_fetch_by_product", "details": str(e)}, status=500)

        # If not found as product_id, try as variant_id (fallback for old data)
        if not grocery_item:
            try:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT 
                            gpv.variant_id, gp.product_name, gp.description, gpv.selling_price, gpv.stock, gpv.is_active, gp.product_id
                        FROM Groceries_ProductVariants_1 gpv
                        JOIN Groceries_Products gp ON gpv.product_id = gp.product_id
                        WHERE gpv.variant_id=%s AND gp.business_id=%s AND gpv.is_active=1
                        """,
                        [item_id, business_id],
                    )
                    grocery_item = cursor.fetchone()
            except Exception as e:
                print("[AddToCart] ERROR at R01 fetch by variant_id:", str(e))
                print(traceback.format_exc())
                return JsonResponse({"error": "Internal server error", "stage": "r01_fetch_by_variant", "details": str(e)}, status=500)

        if not grocery_item:
            return JsonResponse({"error": "Grocery item not found or inactive"}, status=404)

        # Handle potential NULL values safely and ensure correct types
        db_item_id, item_name, description, selling_price, stock, is_active, product_id = grocery_item
        variant_id = int(db_item_id)  # This is the variant_id from database result
        product_id = int(product_id)  # This is the actual product_id we need for cart
        description = description or ""  # Handle NULL description
        selling_price = selling_price or 0  # Handle NULL selling_price
        stock = stock or 0  # Handle NULL stock

        # Insert/Update Groceries_cart with customizations-aware merging
        desired_customizations = customizations_obj if customizations_obj is not None else []
        try:
            with connection.cursor() as cursor:
                # Fetch all existing rows for this product/user/business and match on customizations in Python
                cursor.execute(
                    """
                    SELECT id, quantity, customizations
                    FROM Groceries_cart
                    WHERE user_id=%s AND business_id=%s AND product_id=%s
                    ORDER BY id ASC
                    """,
                    [user_id, business_id, product_id],
                )
                existing_rows = cursor.fetchall()

                matched = None
                for r in existing_rows:
                    try:
                        curr = r[2]
                        if isinstance(curr, (bytes, bytearray)):
                            curr_val = json.loads(curr.decode('utf-8'))
                        elif isinstance(curr, str):
                            curr_val = json.loads(curr)
                        elif curr is None:
                            curr_val = []
                        else:
                            curr_val = curr
                    except Exception:
                        curr_val = []
                    if curr_val == (desired_customizations or []):
                        matched = (r[0], r[1])  # (id, quantity)
                        break

                if matched:
                    cart_id, existing_qty = matched
                    new_qty = existing_qty + quantity
                    if customizations_db is not None:
                        cursor.execute(
                            "UPDATE Groceries_cart SET quantity=%s, customizations=%s, updated_at=NOW() WHERE id=%s",
                            [new_qty, customizations_db, cart_id]
                        )
                    else:
                        # Ensure default [] for empty customizations
                        cursor.execute(
                            "UPDATE Groceries_cart SET quantity=%s, customizations=COALESCE(customizations, JSON_ARRAY()), updated_at=NOW() WHERE id=%s",
                            [new_qty, cart_id]
                        )
                    message = "Groceries Cart increased with quantity"
                else:
                    cursor.execute("SELECT COALESCE(MAX(id), 1100) + 1 FROM Groceries_cart")
                    new_id = cursor.fetchone()[0]
                    cursor.execute(
                        """
                        INSERT INTO Groceries_cart (id, user_id, product_id, quantity, business_id, customizations, added_at, updated_at)
                        VALUES (%s, %s, %s, %s, %s, %s, NOW(), NOW())
                        """,
                        [new_id, user_id, product_id, quantity, business_id, customizations_db if customizations_db is not None else json.dumps([])],
                    )
                    cart_id, new_qty = new_id, quantity
                    message = "Grocery item added to cart successfully"
        except Exception as e:
            print("[AddToCart] ERROR at R01 cart upsert:", str(e))
            print(traceback.format_exc())
            return JsonResponse({"error": "Internal server error", "stage": "r01_cart_upsert", "details": str(e)}, status=500)

        item_details = {
            "item_id": product_id,  # Use product_id as item_id for consistency
            "item_name": item_name,
            "description": description,
            "selling_price": str(selling_price),
            "quantity": new_qty,
            "customizations": customizations_obj if customizations_obj is not None else []
        }

        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT c.id, c.product_id, c.quantity, gp.product_name, gp.description, gpv.selling_price, gp.main_image, c.customizations
                    FROM Groceries_cart c
                    JOIN Groceries_Products gp ON c.product_id = gp.product_id
                    JOIN Groceries_ProductVariants_1 gpv ON gp.product_id = gpv.product_id
                    WHERE c.user_id=%s AND c.business_id=%s AND gpv.is_active=1
                    ORDER BY c.id, gpv.variant_id
                    """,
                    [user_id, business_id],
                )
                cart_rows = cursor.fetchall()
        except Exception as e:
            print("[AddToCart] ERROR at R01 fetch cart rows:", str(e))
            print(traceback.format_exc())
            return JsonResponse({"error": "Internal server error", "stage": "r01_fetch_cart_rows", "details": str(e)}, status=500)

        # Process R01 cart rows and build response
        try:
            grocery_details = []
            for r in cart_rows:
                # Build image URL if available
                image_url = None
                if r[6]:  # main_image column
                    if isinstance(r[6], str):
                        if r[6].startswith('http'):
                            if '/kirazee/media/' in r[6]:
                                media_path = r[6].split('/kirazee/media', 1)[1]
                                image_url = request.build_absolute_uri(f'/kirazee/media{media_path}')
                            else:
                                image_url = r[6]
                        else:
                            image_url = request.build_absolute_uri(f'/kirazee/{r[6]}')

                cust = r[7] if len(r) > 7 else None  # customizations column
                if isinstance(cust, (bytes, bytearray)):
                    try:
                        cust = cust.decode('utf-8')
                    except Exception:
                        cust = None
                try:
                    cust_json = json.loads(cust) if cust else []
                except Exception:
                    cust_json = []

                grocery_details.append({
                    "cart_id": r[0],
                    "item_id": r[1],
                    "quantity": r[2],
                    "item_name": r[3],
                    "description": r[4],
                    "selling_price": str(r[5]),
                    "item_image": image_url,
                    "customizations": cust_json,
                })
        except Exception as e:
            print("[AddToCart] ERROR at R01 build grocery_details:", str(e))
            print(traceback.format_exc())
            return JsonResponse({"error": "Internal server error", "stage": "r01_build_grocery_details", "details": str(e)}, status=500)

        return JsonResponse({"message": message, "item_details": item_details, "grocery_details": grocery_details}, status=200)

    # ---------------- CASE R08 (Fashion) ---------------- #
    elif business_type == "R08":
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT fpv.variant_id, fpv.selling_price, fp.name, fp.description, fp.main_image, fpv.stock
                    FROM fashion_product_variants fpv
                    JOIN fashion_products fp ON fpv.product_id = fp.product_id
                    WHERE fpv.variant_id=%s AND fpv.business_id=%s AND fpv.is_active=1 AND fpv.is_active=1
                    """,
                    [item_id, business_id],
                )
                variant = cursor.fetchone()
        except Exception as e:
            print("[AddToCart] ERROR at R08 fetch variant:", str(e))
            print(traceback.format_exc())
            return JsonResponse({"error": "Internal server error", "stage": "r08_fetch_variant", "details": str(e)}, status=500)

        if not variant:
            return JsonResponse({"error": "Fashion variant not found or inactive"}, status=404)

        variant_id, selling_price, item_name, description, item_image, stock = variant

        # Optional: stock check
        if stock is not None and stock < quantity:
            return JsonResponse({"error": f"Insufficient stock. Only {stock} available."}, status=400)

        # Insert/Update fashion_cart
        try:
            with connection.cursor() as cursor:
                # Check if already in fashion_cart
                cursor.execute(
                    "SELECT id, quantity FROM fashion_cart WHERE user_id=%s AND business_id=%s AND variant_id=%s",
                    [user_id, business_id, variant_id]
                )
                existing = cursor.fetchone()

                if existing:
                    cart_id, existing_qty = existing
                    new_qty = existing_qty + quantity
                    cursor.execute(
                        "UPDATE fashion_cart SET quantity=%s, updated_at=NOW() WHERE id=%s",
                        [new_qty, cart_id]
                    )
                    message = "Fashion Cart quantity updated"
                else:
                    cursor.execute("SELECT COALESCE(MAX(id), 1100) + 1 FROM fashion_cart")
                    new_id = cursor.fetchone()[0]
                    cursor.execute(
                        """
                        INSERT INTO fashion_cart (id, user_id, variant_id, quantity, business_id, customizations, added_at, updated_at)
                        VALUES (%s, %s, %s, %s, %s, %s, NOW(), NOW())
                        """,
                        [new_id, user_id, variant_id, quantity, business_id, customizations_db if customizations_db is not None else json.dumps([])],
                    )
                    cart_id, new_qty = new_id, quantity
                    message = "Fashion item added to cart successfully"
        except Exception as e:
            print("[AddToCart] ERROR at R08 cart upsert:", str(e))
            print(traceback.format_exc())
            return JsonResponse({"error": "Internal server error", "stage": "r08_cart_upsert", "details": str(e)}, status=500)

        item_details = {
            "item_id": variant_id,
            "item_name": item_name,
            "description": description,
            "selling_price": str(selling_price),
            "quantity": new_qty,
            "customizations": customizations_obj if customizations_obj is not None else []
        }

        # Fetch cart items for response (similar to R01)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT c.id, c.variant_id, c.quantity, fp.name, fp.description, fpv.selling_price, fp.main_image, c.customizations
                    FROM fashion_cart c
                    JOIN fashion_product_variants fpv ON c.variant_id = fpv.variant_id
                    JOIN fashion_products fp ON fpv.product_id = fp.product_id
                    WHERE c.user_id=%s AND c.business_id=%s AND fpv.is_active=1
                    ORDER BY c.id, fpv.variant_id
                    """,
                    [user_id, business_id],
                )
                cart_rows = cursor.fetchall()
        except Exception as e:
            print("[AddToCart] ERROR at R08 fetch cart rows:", str(e))
            print(traceback.format_exc())
            return JsonResponse({"error": "Internal server error", "stage": "r08_fetch_cart_rows", "details": str(e)}, status=500)

        try:
            fashion_details = []
            for r in cart_rows:
                # Build image URL if available
                image_url = None
                if r[6]:
                    if isinstance(r[6], str):
                        if r[6].startswith('http'):
                            if '/kirazee/media/' in r[6]:
                                media_path = r[6].split('/kirazee/media', 1)[1]
                                image_url = request.build_absolute_uri(f'/kirazee/media{media_path}')
                            else:
                                image_url = r[6]
                        else:
                            image_url = request.build_absolute_uri(f'/kirazee/{r[6]}')

                cust = r[7] if len(r) > 7 else None
                if isinstance(cust, (bytes, bytearray)):
                    try:
                        cust = cust.decode('utf-8')
                    except Exception:
                        cust = None
                try:
                    cust_json = json.loads(cust) if cust else []
                except Exception:
                    cust_json = []

                fashion_details.append({
                    "cart_id": r[0],
                    "item_id": r[1],
                    "quantity": r[2],
                    "item_name": r[3],
                    "description": r[4],
                    "selling_price": str(r[5]),
                    "item_image": image_url,
                    "customizations": cust_json,
                })
        except Exception as e:
            print("[AddToCart] ERROR at R08 build fashion_details:", str(e))
            print(traceback.format_exc())
            return JsonResponse({"error": "Internal server error", "stage": "r08_build_fashion_details", "details": str(e)}, status=500)

        return JsonResponse({"message": message, "item_details": item_details, "fashion_details": fashion_details}, status=200)

    else:
        return JsonResponse({"error": "Unsupported business type for cart operation"}, status=400)

#Get Cart Items
@csrf_exempt
def get_cart_items(request):
    if request.method != "POST":
        return JsonResponse({"message": "Invalid request method. Use POST"}, status=405)

    user_id = request.GET.get("user_id")
    cart_type = request.GET.get("type")  # Optional: R01 / R02

    if not user_id:
        return JsonResponse({"message": "user_id parameter is required"}, status=400)

    if cart_type == "R01":
        # Groceries cart
        query = """
            SELECT 
                c.id,            -- cart id
                c.product_id as item_id,
                c.quantity,
                gp.product_name as item_name,
                gp.description,
                gpv.selling_price,
                gp.main_image as item_image,
                c.business_id,
                b.businessName,
                c.customizations
            FROM Groceries_cart c
            JOIN Groceries_Products gp ON c.product_id = gp.product_id
            JOIN Groceries_ProductVariants_1 gpv ON gp.product_id = gpv.product_id
            JOIN businesses b ON c.business_id = b.business_id
            WHERE c.user_id = %s AND gpv.is_active = 1
            ORDER BY c.id, gpv.variant_id
        """
    elif cart_type == "R02":
        # Menu cart
        query = """
            SELECT 
                c.id,            -- cart id
                c.menu_id as item_id,
                c.quantity,
                m.item_name,
                m.description,
                m.selling_price,
                m.item_image,    -- Add item_image field
                c.business_id,
                b.businessName,  -- Changed from business_name to businessName
                c.customizations
            FROM menuCart c
            JOIN menuItems m ON c.menu_id = m.item_id
            JOIN businesses b ON c.business_id = b.business_id
            WHERE c.user_id = %s
        """
    elif cart_type == "R08":
        # Fashion cart
        query = """
            SELECT 
                c.id,            -- cart id
                c.variant_id as item_id,
                c.quantity,
                fp.name as item_name,
                fp.description,
                fpv.selling_price,
                fp.main_image as item_image,
                c.business_id,
                b.businessName,
                c.customizations
            FROM fashion_cart c
            JOIN fashion_product_variants fpv ON c.variant_id = fpv.variant_id
            JOIN fashion_products fp ON fpv.product_id = fp.product_id
            JOIN businesses b ON c.business_id = b.business_id
            WHERE c.user_id = %s AND fpv.is_active = 1
            ORDER BY c.id, fpv.variant_id
        """
    else:
        return JsonResponse({"message": "Invalid type. Use R01 for groceries, R02 for menu, or R08 for fashion"}, status=400)

    with connection.cursor() as cursor:
        cursor.execute(query, [user_id])
        rows = cursor.fetchall()

    if not rows:
        return JsonResponse({"message": "Cart is Empty please add the items in the cart"}, status=200)

    # Fetch all business logos in one query
    from django.conf import settings
    from kirazee_app.models import Business
    
    # Get all unique business IDs from the rows
    # Both R01 and R02 now have business_id at index 7
    business_ids = list(set(row[7] for row in rows))
    
    # Create a mapping of business_id to logo URL
    business_logos = {}
    if business_ids:
        businesses = Business.objects.filter(business_id__in=business_ids).only('business_id', 'logo')
        for business in businesses:
            if business.logo:
                business_logos[str(business.business_id)] = request.build_absolute_uri(business.logo.url) if request else ''

    # Group items by business
    business_items = {}
    for row in rows:
        # Both R01 and R02 now have the same column structure
        # R01: c.id, c.item_id, c.quantity, g.item_name, g.description, g.selling_price, g.item_image, c.business_id, b.businessName
        # R02: c.id, c.menu_id, c.quantity, m.item_name, m.description, m.selling_price, m.item_image, c.business_id, b.businessName
        business_id = str(row[7])
        item_image = row[6]
        business_name_index = 8
        
        if business_id not in business_items:
            business_items[business_id] = {
                'business_id': business_id,
                'business_name': row[business_name_index],
                'logo_url': business_logos.get(business_id, ''),
                'items': []
            }
        
        # Build the image URL if available
        image_url = None
        if item_image:
            try:
                # For FileField/ImageField, use .url
                if hasattr(item_image, 'url'):
                    image_url = request.build_absolute_uri(item_image.url) if request else None
                # If it's just a string path
                elif isinstance(item_image, str):
                    # Check if it's already a full URL
                    if item_image.startswith('http'):
                        # Extract the media path from full URL
                        # e.g., https://dev-kirazee.zdotapps.in/kirazee/media/... -> /kirazee/media/...
                        if '/kirazee/media/' in item_image:
                            media_path = item_image.split('/kirazee/media/', 1)[1]
                            image_url = request.build_absolute_uri(f'/kirazee/media/{media_path}')
                        else:
                            # Fallback: use as-is but this shouldn't happen
                            image_url = item_image
                    else:
                        # Relative path
                        image_url = request.build_absolute_uri(f'/kirazee/{item_image}') if request else None
            except Exception as e:
                print(f"Error getting image URL: {e}")
                image_url = None
        
        item_data = {
            'cart_id': row[0],
            'item_id': int(row[1]),  # Ensure item_id is integer from database result
            'quantity': row[2],
            'item_name': row[3] or "",  # Handle NULL item_name
            'description': row[4] or "",  # Handle NULL description
            'selling_price': str(row[5] or 0),  # Handle NULL selling_price
            'image_url': image_url,
            'customizations': (json.loads(row[9]) if len(row) > 9 and isinstance(row[9], str) else (row[9] if len(row) > 9 and row[9] is not None else []))
        }
        
        business_items[business_id]['items'].append(item_data)

    return JsonResponse({
        "cart_details": list(business_items.values())
    }, status=200, safe=False)

@csrf_exempt
@api_view(['POST', 'DELETE'])
def update_cart_quantity(request):
    """
    Update quantity of cart items or delete items
    
    POST /update-cart-quantity?id={cart_id}&type=R01&action=inc/dec
    DELETE /update-cart-quantity?user_id=123&item_id=456&type=R01
    DELETE /update-cart-quantity?user_id=123  # Deletes entire cart
    """
    if request.method == 'DELETE':
        # Handle DELETE request
        user_id = request.GET.get("user_id")
        item_id = request.GET.get("cart_id")
        cart_type = request.GET.get("type")  # R01 -> groceries, R02 -> menu
        
        if not user_id:
            return JsonResponse({"message": "user_id is required"}, status=400)
            
        try:
            if item_id and cart_type:
                # Delete specific item
                if cart_type == "R01":
                    deleted = GroceriesCart.objects.filter(id=item_id, user_id=user_id).delete()
                elif cart_type == "R02":
                    deleted = MenuCart.objects.filter(id=item_id, user_id=user_id).delete()
                elif cart_type == "R08":
                    with connection.cursor() as cursor:
                        cursor.execute("DELETE FROM fashion_cart WHERE id=%s AND user_id=%s", [item_id, user_id])
                        deleted = cursor.rowcount
                else:
                    return JsonResponse({"message": "Invalid type. Use R01, R02, or R08"}, status=400)
                    
                if deleted[0] > 0:
                    return JsonResponse({"message": "Item removed from cart"}, status=200)
                else:
                    return JsonResponse({"message": "Item not found in your cart"}, status=404)
            else:
                # Delete entire cart for user
                deleted_grocery = GroceriesCart.objects.filter(user_id=user_id).delete()
                deleted_menu = MenuCart.objects.filter(user_id=user_id).delete()
                total_deleted = deleted_grocery[0] + deleted_menu[0]
                
                if total_deleted > 0:
                    return JsonResponse({"message": f"Removed {total_deleted} items from cart"}, status=200)
                else:
                    return JsonResponse({"message": "Your cart is already empty"}, status=200)
                    
        except Exception as e:
            return JsonResponse({"message": f"Error processing request: {str(e)}"}, status=500)
    
    # Handle POST request (existing functionality)
    # New mode: JSON payload with item_id and quantity (useful for R08)
    if request.content_type == 'application/json':
        data = request.data
        item_id = data.get('item_id')
        quantity = data.get('quantity')
        cart_type = data.get('type')  # Required for R08
        user_id_from_body = data.get('user_id')
        user_id = user_id_from_body or request.GET.get('user_id')

        if not all([item_id is not None, quantity is not None, cart_type, user_id]):
            return JsonResponse({"message": "item_id, quantity, type, and user_id are required in JSON payload"}, status=400)

        try:
            quantity = int(quantity)
        except (ValueError, TypeError):
            return JsonResponse({"message": "quantity must be an integer"}, status=400)

        if cart_type == "R08":
            # Update fashion_cart directly
            with connection.cursor() as cursor:
                if quantity > 0:
                    cursor.execute(
                        "UPDATE fashion_cart SET quantity=%s, updated_at=NOW() WHERE variant_id=%s AND user_id=%s",
                        [quantity, item_id, user_id]
                    )
                    if cursor.rowcount == 0:
                        return JsonResponse({"message": "Fashion item not found in cart"}, status=404)
                    return JsonResponse({"message": "Quantity updated", "quantity": quantity}, status=200)
                else:
                    cursor.execute("DELETE FROM fashion_cart WHERE variant_id=%s AND user_id=%s", [item_id, user_id])
                    return JsonResponse({"message": "Item removed from cart"}, status=200)
        else:
            return JsonResponse({"message": "JSON payload mode currently supports R08 only"}, status=400)

    # Legacy mode: query params for R01/R02
    cart_id = request.GET.get("id")
    cart_type = request.GET.get("type")  # R01 -> groceries, R02 -> menu
    action = request.GET.get("action")   # "inc" or "dec"

    if not cart_id or not cart_type or not action:
        return JsonResponse({"message": "id, type, and action are required (legacy mode)"}, status=400)

    try:
        if cart_type == "R01":
            cart_item = GroceriesCart.objects.get(id=cart_id)
        elif cart_type == "R02":
            cart_item = MenuCart.objects.get(id=cart_id)
        elif cart_type == "R08":
            with connection.cursor() as cursor:
                cursor.execute("SELECT quantity FROM fashion_cart WHERE id=%s", [cart_id])
                row = cursor.fetchone()
                if not row:
                    return JsonResponse({"message": "Cart item not found"}, status=404)
                current_qty = row[0]
        else:
            return JsonResponse({"message": "Invalid type. Use R01, R02, or R08"}, status=400)

    except (GroceriesCart.DoesNotExist, MenuCart.DoesNotExist):
        return JsonResponse({"message": "Cart item not found"}, status=404)

    if action == "inc":
        if cart_type == "R08":
            with connection.cursor() as cursor:
                cursor.execute("UPDATE fashion_cart SET quantity=quantity+1, updated_at=NOW() WHERE id=%s", [cart_id])
                cursor.execute("SELECT quantity FROM fashion_cart WHERE id=%s", [cart_id])
                new_qty = cursor.fetchone()[0]
            return JsonResponse({"message": "Quantity increased", "quantity": new_qty}, status=200)
        else:
            cart_item.quantity += 1
            cart_item.save()
            return JsonResponse({"message": "Quantity increased", "quantity": cart_item.quantity}, status=200)

    elif action == "dec":
        if cart_type == "R08":
            if current_qty > 1:
                with connection.cursor() as cursor:
                    cursor.execute("UPDATE fashion_cart SET quantity=quantity-1, updated_at=NOW() WHERE id=%s", [cart_id])
                    cursor.execute("SELECT quantity FROM fashion_cart WHERE id=%s", [cart_id])
                    new_qty = cursor.fetchone()[0]
                return JsonResponse({"message": "Quantity decreased", "quantity": new_qty}, status=200)
            else:
                with connection.cursor() as cursor:
                    cursor.execute("DELETE FROM fashion_cart WHERE id=%s", [cart_id])
                return JsonResponse({"message": "Item removed from cart"}, status=200)
        else:
            if cart_item.quantity > 1:
                cart_item.quantity -= 1
                cart_item.save()
                return JsonResponse({"message": "Quantity decreased", "quantity": cart_item.quantity}, status=200)
            else:
                cart_item.delete()
                return JsonResponse({"message": "Item removed from cart"}, status=200)

    else:
        return JsonResponse({"message": "Invalid action. Use inc or dec"}, status=400)

