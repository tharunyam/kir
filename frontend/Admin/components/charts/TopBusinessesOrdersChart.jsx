import React from 'react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell } from 'recharts';

const TopBusinessesOrdersChart = ({ data }) => {
  // Filter out businesses with zero orders and take top 5
  const topBusinesses = data
    .filter(business => business.total_orders > 0)
    .slice(0, 5)
    .map(business => ({
      name: business.business_name.length > 15 ? business.business_name.substring(0, 15) + '...' : business.business_name,
      orders: business.total_orders
    }));

  // Professional color palette
  const colors = ['#2563eb', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6'];

  return (
    <div className="chart-widget" style={{ background: 'white', padding: '16px', borderRadius: '8px', height: '280px', width: '100%', minHeight: '280px' }}>
      <h3 style={{ fontSize: '14px', fontWeight: '600', marginBottom: '12px', color: '#374151' }}>Top 5 Businesses by Orders</h3>
      <ResponsiveContainer width="100%" height={200} minWidth={250}>
        <BarChart data={topBusinesses}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e5e7eb" />
          <XAxis dataKey="name" angle={-45} textAnchor="end" height={60} tick={{ fontSize: '11px' }} stroke="#6b7280" />
          <YAxis tick={{ fontSize: '11px' }} stroke="#6b7280" />
          <Tooltip 
            formatter={(value) => [value, 'Orders']}
            contentStyle={{ backgroundColor: 'rgba(255, 255, 255, 0.95)', border: '1px solid #e5e7eb', borderRadius: '6px', fontSize: '12px' }}
          />
          <Bar dataKey="orders" radius={[4, 4, 0, 0]}>
            {topBusinesses.map((entry, index) => (
              <Cell 
                key={`cell-${index}`} 
                fill={colors[index % colors.length]} 
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};

export default TopBusinessesOrdersChart;
