import React from 'react';
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts';

const DeliveryPartnersChart = ({ data }) => {
  const statusCount = data.reduce((acc, partner) => {
    acc[partner.status] = (acc[partner.status] || 0) + 1;
    return acc;
  }, {});

  const chartData = [
    { name: 'Available', value: statusCount['Available'] || 0, color: '#10b981' },
    { name: 'Busy', value: statusCount['Busy'] || 0, color: '#f59e0b' },
    { name: 'Unavailable', value: statusCount['Unavailable'] || 0, color: '#ef4444' }
  ].filter(item => item.value > 0);

  const total = data.length;

  return (
    <div style={{ 
      background: 'white', 
      padding: '20px', 
      borderRadius: '12px', 
      border: '1px solid #e5e7eb',
      boxShadow: '0 1px 3px rgba(0,0,0,0.1)',
      height: 'auto'
    }}>
      <h3 style={{ 
        margin: '0 0 16px 0', 
        fontSize: '16px', 
        fontWeight: '600',
        color: '#1f2937'
      }}>
        Delivery Partners Status
      </h3>
      
      <div style={{ display: 'flex', alignItems: 'center', gap: '24px' }}>
        {/* Compact Pie Chart */}
        <div style={{ flex: '0 0 140px' }}>
          <ResponsiveContainer width={140} height={140}>
            <PieChart>
              <Pie
                data={chartData}
                cx="50%"
                cy="50%"
                innerRadius={45}
                outerRadius={65}
                paddingAngle={2}
                dataKey="value"
              >
                {chartData.map((entry, index) => (
                  <Cell key={`cell-${index}`} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip 
                formatter={(value) => [value, 'Partners']}
                contentStyle={{ 
                  backgroundColor: 'white', 
                  border: '1px solid #e5e7eb', 
                  borderRadius: '6px',
                  fontSize: '12px'
                }}
              />
            </PieChart>
          </ResponsiveContainer>
        </div>

        {/* Stats Grid */}
        <div style={{ flex: 1, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
          <div style={{ 
            padding: '12px', 
            background: '#f9fafb', 
            borderRadius: '8px',
            border: '1px solid #e5e7eb'
          }}>
            <div style={{ fontSize: '11px', color: '#6b7280', marginBottom: '4px', fontWeight: '500' }}>
              Total Partners
            </div>
            <div style={{ fontSize: '24px', fontWeight: '700', color: '#1f2937' }}>
              {total}
            </div>
          </div>

          <div style={{ 
            padding: '12px', 
            background: '#ecfdf5', 
            borderRadius: '8px',
            border: '1px solid #a7f3d0'
          }}>
            <div style={{ fontSize: '11px', color: '#059669', marginBottom: '4px', fontWeight: '500' }}>
              Available
            </div>
            <div style={{ fontSize: '24px', fontWeight: '700', color: '#10b981' }}>
              {statusCount['Available'] || 0}
            </div>
          </div>

          <div style={{ 
            padding: '12px', 
            background: '#fef3c7', 
            borderRadius: '8px',
            border: '1px solid #fcd34d'
          }}>
            <div style={{ fontSize: '11px', color: '#d97706', marginBottom: '4px', fontWeight: '500' }}>
              Busy
            </div>
            <div style={{ fontSize: '24px', fontWeight: '700', color: '#f59e0b' }}>
              {statusCount['Busy'] || 0}
            </div>
          </div>

          <div style={{ 
            padding: '12px', 
            background: '#fee2e2', 
            borderRadius: '8px',
            border: '1px solid #fca5a5'
          }}>
            <div style={{ fontSize: '11px', color: '#dc2626', marginBottom: '4px', fontWeight: '500' }}>
              Unavailable
            </div>
            <div style={{ fontSize: '24px', fontWeight: '700', color: '#ef4444' }}>
              {statusCount['Unavailable'] || 0}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default DeliveryPartnersChart;
